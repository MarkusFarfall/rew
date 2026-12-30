const fs=require("node:fs")
const validator=require("gltf-validator")
const bytes=fs.readFileSync(process.argv[2])
validator.validateBytes(new Uint8Array(bytes),{maxIssues:40}).then(({issues,info})=>{
 const {numErrors,numWarnings,truncated,messages}=issues
 console.log(JSON.stringify({numErrors,numWarnings,truncated,diagnostics:messages.map(({code,pointer,severity})=>({code,pointer,severity})),vertices:info?.totalVertexCount,triangles:info?.totalTriangleCount}))
}).catch(()=>{process.exitCode=1})
