"""Local perspective fit for Blender previews. Points use world units and top-left pixels."""
import math


def fit(spec):
    try:
        import numpy as np
    except ImportError as exc:
        raise ValueError("Camera matching needs NumPy locally. Use an existing named camera instead.") from exc

    def vector(v, n):
        return (isinstance(v, list) and len(v) == n and
                all(type(x) in (float, int) and abs(x) <= 1e12 for x in v))

    if not isinstance(spec, dict) or set(spec) - {"size", "points", "check", "focal_px"}:
        raise ValueError("Expected size, points, optional check and focal_px")
    size = spec.get("size")
    if not vector(size, 2) or not all(type(v) is int and 16 <= v <= 50000 for v in size) or max(size)>32*min(size):
        raise ValueError("Use displayed photo size [width,height] in pixels")
    width, height = size
    points, check = spec.get("points"), spec.get("check", {})
    if (not isinstance(points, dict) or not 6 <= len(points) <= 64 or
            not isinstance(check, dict) or len(check)>64 or points.keys() & check.keys()):
        raise ValueError("Use 6-64 distinct fitting landmarks and separate optional check points")
    for name, pair in {**points, **check}.items():
        if (not isinstance(name,str) or not name.strip() or len(name)>80 or not isinstance(pair,list) or len(pair)!=2 or
                not vector(pair[0],3) or not vector(pair[1],2) or
                not (0 <= pair[1][0] < width and 0 <= pair[1][1] < height)):
            raise ValueError("Each named point needs [[world_x,y,z],[pixel_x,y]] inside the photo")
    if any(len({tuple(p[i]) for p in points.values()}) != len(points) for i in (0,1)):
        raise ValueError("Duplicate fitting points")
    fixed = spec.get("focal_px")
    if fixed is not None and (type(fixed) not in (float,int) or not .25*width <= fixed <= 30*width):
        raise ValueError("Check focal_px in displayed image pixels")

    # Normalize world scale so the same steps work on small parts and architecture.
    xyz, uv = (np.array(a, dtype=float) for a in zip(*points.values()))
    origin = xyz.mean(axis=0)
    radius = np.linalg.norm(xyz-origin, axis=1).max()
    if radius < 1e-12:
        raise ValueError("Fitting points coincide")
    world = (xyz-origin)/radius
    center = np.array(size)*.5
    pixels = uv-center
    span = float(np.ptp(uv, axis=0).max())
    if (np.linalg.svd(world, compute_uv=False)[-1] < .015 or
            np.linalg.svd(uv-uv.mean(axis=0), compute_uv=False)[-1] < .04*span or span < 16):
        raise ValueError("Spread landmarks across the object, including clearly different depths")

    # Closest orthonormal pair to the scaled orthographic estimate.
    affine = np.linalg.lstsq(world, pixels, rcond=None)[0].T
    u, scales, vt = np.linalg.svd(affine, full_matrices=False)
    axes = u @ vt
    initial = np.vstack((axes, np.cross(*axes)))

    def project(rotation, shift, focal):
        cam = world @ rotation.T + shift
        return focal*cam[:,:2]/cam[:,2:] - pixels

    def refine(start):
        rot = initial.copy()
        focal = start
        distance = max(1.1, focal / max(scales.mean(), 1e-9))
        shift = np.r_[pixels.mean(axis=0)*distance/focal, distance]
        residual = project(rot, shift, focal)
        damping = .001
        for _ in range(70):
            # Left-multiply by a small rotation about the landmark centroid.
            x,y,z = (world @ rot.T).T
            depth = z+shift[2]
            jac = np.zeros((len(points), 2, 7))
            for i,(a,b,c) in enumerate(((0,z,-y),(-z,0,x))):
                ratio = ((x,y)[i]+shift[i])/depth
                jac[:,i,0] = a-ratio*y
                jac[:,i,1] = b+ratio*x
                jac[:,i,2] = c
                jac[:,i,3+i] = 1
                jac[:,i,5] = -ratio
                jac[:,i,:6] *= (focal/depth)[:,None]
                jac[:,i,6] = ratio*focal
            j = jac.reshape(-1,7)[:,:6 if fixed else 7]
            normal = j.T @ j
            step = np.linalg.solve(normal+damping*np.diag(normal.diagonal()+1e-8), -j.T @ residual.ravel())
            a,b,c = step[:3]
            skew = np.array([[0,-c,b],[c,0,-a],[-b,a,0]])
            theta = np.linalg.norm(step[:3])
            if theta > 1:
                damping *= 10
                continue
            update = np.eye(3)+np.sinc(theta/np.pi)*skew+.5*np.sinc(theta/(2*np.pi))**2*(skew@skew)
            new_rot, new_shift = update @ rot, shift+step[3:6]
            new_f = fixed or float(np.clip(focal*math.exp(np.clip(step[6],-1,1)),.25*width,30*width))
            if new_shift[2] <= 1.001:
                damping *= 10
                continue
            trial = project(new_rot, new_shift, new_f)
            gain = float((residual**2).sum() - (trial**2).sum())
            if gain > 0:
                rot,shift,focal,residual = new_rot,new_shift,new_f,trial
                damping = max(1e-10,damping/3)
                if gain < 1e-10:
                    break
            else:
                damping *= 10
                if damping > 1e10:
                    break
        return float((residual**2).sum()),rot,shift,focal

    starts = [fixed] if fixed else [width*k for k in (.7,1.5,4)]
    cost,rotation,shift,focal = min((refine(f) for f in starts), key=lambda r:r[0])
    # Computer vision has Y down and Z forward. Blender cameras look along -Z.
    matrix = np.eye(4)
    matrix[:3,:3] = rotation.T @ np.diag([1,-1,-1])
    matrix[:3,3] = origin-radius*(rotation.T @ shift)

    def errors(group):
        out={}
        for label,(point,target) in group.items():
            q = rotation @ ((np.array(point)-origin)/radius) + shift
            if q[2] <= 0:
                out[label] = {"visible":False}
                continue
            projected = center + focal*q[:2]/q[2]
            delta = projected-target
            out[label] = dict(projected=projected.round(2).tolist(), delta=delta.round(2).tolist(),
                              error_px=round(float(np.linalg.norm(delta)),3))
        return out

    measured=errors(points)
    rms=math.sqrt(cost/len(points))
    warnings=[]
    if rms > .02*span or max(p["error_px"] for p in measured.values()) > .04*span:
        warnings.append("Large fitting errors. Check point identities, variant, camera distortion and cropping.")
    if not fixed and (focal <= .251*width or focal >= 29.99*width):
        warnings.append("Focal estimate reached a limit. Supply calibrated focal_px or better depth landmarks.")
    pose=dict(matrix=matrix.tolist(),size=size,lens_mm=36*focal/width,
              clip=[float(radius*(shift[2]-1)*.1),float(radius*(shift[2]+1)*10)])
    guidance = ("Check held-out points and inspect the preview. Residuals include annotation and model errors.")
    if not check:
        guidance += " No independent points. Add check landmarks before drawing conclusions."
    if not fixed and focal>5*width:
        guidance += " Nearly orthographic view. Focal length and distance are weakly constrained."
    return dict(camera=pose, guidance=guidance, focal_px=round(focal,3), estimated=fixed is None,
                rms_px=round(rms,3), points=measured, check=errors(check), warnings=warnings)
