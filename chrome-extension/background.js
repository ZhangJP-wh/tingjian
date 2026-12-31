const services=['http://127.0.0.1:8765','http://127.0.0.1:18765']
async function download(item) {
  const u=new URL(item.url)
  if (!/^https?:$/.test(u.protocol)||u.username||u.password) throw Error('链接格式不支持')
  if (item.direct) {
    const ext=u.pathname.match(/\.(mp4|webm|mov|m4v)$/i)?.[1]
    if (!ext) throw Error('无法识别视频格式')
    const name=item.title.replace(/[\\/:*?"<>|\x00-\x1f]/g,'_').replace(/^\.+|\.(mp4|webm|mov|m4v)$/gi,'').slice(0,70).trim()
    await chrome.downloads.download({url:u.href,filename:(name||'视频')+'.'+ext,conflictAction:'uniquify'})
    return {message:'已提交至 Chrome 下载'}
  }
  for (const service of services) {
    let reply
    try {
      reply=await fetch(service+'/extension/mp4',{method:'POST',redirect:'error',credentials:'omit',
        headers:{'Content-Type':'application/json','X-Media-Download':'1'},
        body:JSON.stringify({url:u.href}),signal:AbortSignal.timeout(8000)})
    } catch(e) {
      if (e.name==='TimeoutError') throw Error('响应超时，请先核对任务列表')
      continue
    }
    if (reply.status===404) continue
    const data=await reply.json().catch(()=>({}))
    if (!(reply.ok||reply.status===409&&data.duplicate)||!/^[a-f0-9]{24}$/.test(data.id)) throw Error(data.message||'添加失败，请检查本机服务')
    const message=data.duplicate?'已有任务 #'+data.serial+(data.busy?' · 处理中':data.hasVideo?' · 已有视频':' · 可在任务中补做 MP4'):'已加入 MP4 队列'
    return {message,link:service+'/#task-'+data.id}
  }
  throw Error('请启动或更新本机「音视频下载」后重试')
}
chrome.runtime.onMessage.addListener((request,sender,respond)=>{
  if (sender.url!==chrome.runtime.getURL('popup.html')||request.type!=='download') return
  download(request.item).then(respond,e=>respond({error:e.message}))
  return true
})
