const menuId = 'send-to-tingjian'
const services = ['http://127.0.0.1:18765', 'http://127.0.0.1:8765']
const unavailable = '请启动新版听笺后再试。已运行旧版时，请先等当前任务结束，再重启听笺。'

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: menuId,
    title: '发送给听笺 · 文字稿和 AI 总结',
    contexts: ['all'],
    documentUrlPatterns: ['http://*/*', 'https://*/*']
  })
})

chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId !== menuId) return
  sendToTingjian(info, tab).catch(error => {
    chrome.tabs.create({
      url: chrome.runtime.getURL('status.html') + '#' + encodeURIComponent(error.message)
    })
  })
})

async function submit(service, payload) {
  return fetch(service + '/chrome-submit', {
    method: 'POST',
    redirect: 'error',
    credentials: 'omit',
    headers: {'Content-Type': 'application/json', 'X-Tingjian-Chrome': '1'},
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(5000)
  })
}

async function sendToTingjian(info, tab) {
  const urls = [...new Set([
    info.frameUrl,
    info.mediaType === 'video' || info.mediaType === 'audio' ? info.srcUrl : null,
    info.pageUrl, tab?.url, info.linkUrl
  ].filter(url => /^https?:\/\//i.test(url || '') && url.length <= 8192))]
  for (const service of services) {
    let reply
    try {
      reply = await submit(service, {urls})
    } catch (error) {
      if (error.name === 'TimeoutError') throw new Error('听笺响应超时，请先检查任务列表再重试。')
      continue
    }
    if (reply.status === 404) continue
    let data = await reply.json().catch(() => ({}))
    if (data.code === 'no_work' && tab?.id != null) {
      const embedded = await findEmbedded(tab.id)
      if (embedded.length) {
        try {
          reply = await submit(service, {embedded})
          data = await reply.json().catch(() => ({}))
        } catch {
          throw new Error('连接听笺中断，请先检查任务列表再重试。')
        }
      }
    }
    if ((reply.ok || (reply.status === 409 && data.duplicate)) && /^[0-9a-f]{24}$/.test(data.id)) {
      await chrome.tabs.create({url: service + '/#task-' + data.id})
      return
    }
    throw new Error(data.message || unavailable)
  }
  throw new Error(unavailable)
}

async function findEmbedded(tabId) {
  try {
    const [frame] = await chrome.scripting.executeScript({
      target: {tabId},
      func: () => [...document.querySelectorAll('iframe[src]')].map(node => node.src)
        .filter(url => /^https?:\/\//i.test(url) && url.length <= 8192).slice(0, 100)
    })
    return frame?.result || []
  } catch {
    return []
  }
}
