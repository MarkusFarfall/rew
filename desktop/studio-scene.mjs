// Optional development hook. Works with Three.js and R3F (install in useEffect).
export function observeScene(renderer, scene) {
  const canvas=renderer.domElement
  const previous=scene.onAfterRender
  let frame=0, snapshot, lastCamera, last=0
  const intervals=[]
  function after(...args) {
    previous?.apply(this,args)
    if(args[0]!==renderer || renderer.getRenderTarget())return
    const {calls,triangles}=renderer.info.render
    const now=performance.now()
    if(last && now-last>500)intervals.length=0
    else if(last && now>last){
      intervals.push(now-last)
      if(intervals.length>90)intervals.shift()
    }
    last=now
    const camera=lastCamera=args[2]
    const pose=camera?.isCamera?[...camera.matrixWorld.elements,...camera.projectionMatrix.elements].map(v=>+v.toFixed(5)):undefined
    snapshot={frame:++frame,calls,triangles,pose,memory:{...renderer.info.memory},programs:renderer.info.programs?.length,at:Math.round(now)}
  }
  const read=(framed,targets)=>{
    if(!snapshot)return
    // Scene traversal belongs to the observer, not every animation frame.
    const objects=[]
    let visibleMeshes=0,missingMaterials=0,named=0
    scene.traverseVisible(o=>{
      if(o.isMesh){visibleMeshes++;if(!o.material||Array.isArray(o.material)&&!o.material.length)missingMaterials++}
      if(o.name)named++
      if(o.name&&(targets?targets.includes(o.name)&&objects.length<81:(objects.length<80||o.name===framed&&objects.length===80)))
        objects.push({name:o.name.slice(0,90),matrix:o.matrixWorld.elements.slice()})
    })
    const frameMs=intervals.length>=10&&performance.now()-last<500?intervals.reduce((a,b)=>a+b,0)/intervals.length:null
    const stats={...snapshot,objects,named,visibleMeshes,missingMaterials,frameMs:frameMs&&+frameMs.toFixed(2),fps:frameMs&&Math.round(1000/frameMs),samples:intervals.length}
    if(!framed||!lastCamera?.isCamera)return stats
    const m=lastCamera.projectionMatrix.clone().multiply(lastCamera.matrixWorldInverse)
    scene.traverseVisible(o=>{
      if(o.name!==framed||!o.isMesh||o.isSkinnedMesh||o.isInstancedMesh||o.morphTargetInfluences?.length)return
      const row=objects.find(r=>r.name===framed)
      if(!row)return
      if(!o.geometry.boundingBox)o.geometry.computeBoundingBox()
      const bounds=o.geometry.boundingBox.clone().applyMatrix4(m.clone().multiply(o.matrixWorld))
      row.bounds=[...bounds.min.toArray(),...bounds.max.toArray()]
    })
    return stats
  }
  scene.onAfterRender=after
  canvas.__studioRead=read
  return ()=>{
    if(scene.onAfterRender===after)scene.onAfterRender=previous
    if(canvas.__studioRead===read)delete canvas.__studioRead
  }
}
