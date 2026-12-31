const $=id=>document.getElementById(id)
let rows=[],busy=false
function update(){
  const query=$('search').value.trim().toLowerCase()
  for(const row of rows) row.label.hidden=!row.item.title.toLowerCase().includes(query)
  const available=rows.filter(r=>!r.label.hidden&&!r.input.disabled)
  const count=available.filter(r=>r.input.checked).length
  $('all').checked=count>0&&count===available.length
  $('all').indeterminate=count>0&&count<available.length
  $('all').disabled=busy||!available.length
  $('count').textContent=rows.filter(r=>!r.label.hidden).length+' 个视频 · 已选 '+count
  $('download').disabled=busy||!count
  $('download').textContent=busy?'提交中…':count?'下载所选 ('+count+')':'下载所选'
  $('refresh').disabled=busy
  $('search').disabled=busy
  if(rows.length){
    $('empty').hidden=rows.some(r=>!r.label.hidden)
    $('empty').textContent='没有匹配的视频，请换个关键词。'
  }
}
function add(item){
  const label=document.createElement('label'),input=document.createElement('input')
  input.type='checkbox'
  input.onchange=update
  const box=document.createElement('span'),title=document.createElement('b'),meta=document.createElement('small'),result=document.createElement('small')
  title.textContent=item.title
  meta.textContent=[item.source,new URL(item.url).hostname,item.part>1?'第 '+item.part+' P':''].filter(Boolean).join(' · ')
  box.append(title,meta,result)
  label.append(input,box)
  $('list').append(label)
  rows.push({item,label,input,result})
}
async function scan(){
  busy=true
  rows=[]
  $('list').replaceChildren()
  $('search').value=''
  $('search').hidden=true
  $('empty').hidden=false
  $('empty').textContent='正在读取当前页面…'
  $('status').textContent='平台视频下载为 MP4，直链保留原格式。'
  update()
  try{
    const [tab]=await chrome.tabs.query({active:true,currentWindow:true})
    if(!tab?.id||!/^https?:\/\//i.test(tab.url||''))throw Error()
    const [frame]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:scanPage})
    for(const item of frame.result) add(item)
    if(!rows.length)$('empty').textContent='未找到可识别的视频。请打开视频详情页或播放视频后重新扫描。'
    else if(rows.length===1||rows[0].item.source==='当前视频')rows[0].input.checked=true
    $('search').hidden=rows.length<6
  }catch{
    $('empty').textContent='无法读取这个页面。请在普通网页中点击扩展图标。'
  }finally{busy=false;update()}
}
$('search').oninput=update
$('refresh').onclick=scan
$('all').onchange=()=>{
  for(const row of rows)if(!row.label.hidden&&!row.input.disabled)row.input.checked=$('all').checked
  update()
}
$('download').onclick=async()=>{
  const chosen=rows.filter(r=>r.input.checked&&!r.label.hidden&&!r.input.disabled)
  if(busy||!chosen.length)return
  busy=true
  update()
  $('status').textContent='正在提交所选视频…'
  let failed=0
  await Promise.all(chosen.map(async row=>{
    row.input.disabled=true
    const result=row.result
    result.className=''
    result.textContent='正在提交…'
    try{
      const reply=await chrome.runtime.sendMessage({type:'download',item:row.item})
      if(reply.error)throw Error(reply.error)
      row.input.checked=false
      result.textContent=reply.message
      if(reply.link){
        const link=document.createElement('a')
        link.href=reply.link
        link.target='_blank'
        link.rel='noopener'
        link.textContent='查看任务 ↗'
        result.append(link)
      }
    }catch(e){
      failed++
      result.className='error'
      result.textContent=e.message
      row.input.disabled=false
    }
  }))
  $('status').textContent=failed?failed+' 项提交失败，可重试。':'已处理 '+chosen.length+' 项，详情见上方。'
  busy=false
  update()
}
scan()
