# BabylonJS Editor Preview (experimental, Windows)

Select this local plugin directory in a trusted Editor project. Reopen the project.
The plugin uses a local Windows named pipe. No Claude configuration or API key is needed.
Use only on a trusted single-user machine. The random pipe name is not an access control policy.

From this folder run

    python probe.py status
    python probe.py meshes
    python probe.py capture --out frame.png

Use --scene with the exact path printed by status if more than one project is open.
Existing output files are never overwritten. The preview uses the current editor camera
and performs one WebGL render. Scene render callbacks may run. WebGPU and Play are
untested. Removing the plugin and restarting the editor stops the listener.
A crash may leave a stale JSON record under %LOCALAPPDATA%/Bridge Studio/Preview.
The probe ignores disconnected records. This prototype is separate from Studio releases.
