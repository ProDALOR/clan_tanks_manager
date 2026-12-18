import {context} from 'esbuild'
import {createServer} from 'node:http'
import {request} from 'node:https'
import {readFile} from 'node:fs/promises'
import {watch} from 'node:fs'
import {fileURLToPath} from 'node:url'

process.chdir(fileURLToPath(new URL('../',import.meta.url)))
const port=Number(process.env.CTM_DEV_PORT||5173)
const local='http://127.0.0.1:'+port
const site=new URL((process.env.CTM_DEV_SITE||'https://445m.ru/ctm').replace(/\/+$/,'')+'/')
const portal=new URL('../',site)
const clients=new Set()
let bundle
function notify(change){
  for(const client of clients)client.write('data: '+change+'\n\n')
}
const build=await context({
  entryPoints:['frontend/main.jsx'],loader:{'.ps1':'text'},bundle:true,write:false,sourcemap:'inline',
  define:{CTM_DEMO:'false','process.env.NODE_ENV':'"development"'},
  plugins:[{name:'reload',setup(ctx){
    ctx.onEnd(result=>{
      if(result.errors.length)return
      bundle=result.outputFiles[0].contents
      notify('js')
    })
  }}]
})
await build.watch()
let timer
watch('web',(_,file)=>{
  if(!['index.html','hero.png','style.css'].includes(file))return
  clearTimeout(timer)
  timer=setTimeout(()=>notify(file),80)
})
const reload=`<script>
new EventSource('./__dev').onmessage=({data})=>{
  if(data==='style.css')document.querySelector('link[rel=stylesheet]').href='./style.css?t='+Date.now()
  else location.reload()
}
</script>`

function proxy(req,res,path,search){
  const config=path==='api/mod/config' && req.method==='POST'
  if(!config && req.method!=='GET')return res.writeHead(405).end()
  if(config && req.headers.origin!==local)return res.writeHead(403).end()
  const url=new URL(site)
  url.pathname+=path
  url.search=search
  const headers={}
  for(const key of ['accept','accept-encoding','if-none-match','if-modified-since']){
    if(req.headers[key])headers[key]=req.headers[key]
  }
  const upstream=request(url,{method:req.method,headers},response=>{
    for(const key of ['content-type','content-encoding','cache-control','etag','last-modified','x-ctm-version']){
      if(response.headers[key])res.setHeader(key,response.headers[key])
    }
    res.writeHead(response.statusCode)
    response.on('error',()=>res.destroy())
    response.pipe(res)
  })
  upstream.setTimeout(path==='api/events'?65000:20000,()=>upstream.destroy())
  upstream.on('error',()=>{
    if(!res.headersSent)res.writeHead(502).end('CTM upstream unavailable')
    else res.destroy()
  })
  res.on('close',()=>upstream.destroy())
  upstream.end()
}

createServer(async(req,res)=>{
  if(req.headers.host!==new URL(local).host)return res.writeHead(403).end()
  try{
    const {pathname,search}=new URL(req.url,local)
    if(pathname==='/'||pathname==='/ctm')return res.writeHead(302,{Location:'/ctm/'+search}).end()
    if(!pathname.startsWith('/ctm/'))return res.writeHead(404).end()
    const path=pathname.slice(5)
    if(path.startsWith('api/')||path.startsWith('art/'))return proxy(req,res,path,search)
    res.setHeader('Cache-Control','no-store')
    if(path==='__dev'){
      res.writeHead(200,{'Content-Type':'text/event-stream'})
      res.write(': connected\n\n')
      clients.add(res)
      res.on('close',()=>clients.delete(res))
      return
    }
    if(path===''||path==='index.html'){
      const html=await readFile('web/index.html','utf8')
      return res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'}).end(html
        .replace('id="root"', 'id="root" data-portal="'+portal.href+'"')
        .replace('</body>',reload+'</body>'))
    }
    if(path==='app.js'){
      if(!bundle)await build.rebuild()
      return res.writeHead(200,{'Content-Type':'application/javascript'}).end(bundle)
    }
    if(path==='style.css'||path==='hero.png'){
      const body=await readFile('web/'+path)
      return res.writeHead(200,{'Content-Type':path==='style.css'?'text/css':'image/png'}).end(body)
    }
    res.writeHead(404).end()
  }catch{res.writeHead(500).end('Check dev server logs')}
}).listen(port,'127.0.0.1',()=>console.log(local+'/ctm/ -> '+site.href))
