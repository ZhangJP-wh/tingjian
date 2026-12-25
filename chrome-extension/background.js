const menuId = 'send-to-tingjian'
const services = ['http://127.0.0.1:8765', 'http://127.0.0.1:18765']
const unavailable = '请启动新版听笺后再试。已运行旧版时，请先等当前任务结束，再重启听笺。'

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: menuId,
      title: '发送给听笺 · 文字稿和 AI 总结',
      contexts: ['all'],
      documentUrlPatterns: ['http://*/*', 'https://*/*']
    })
  })
})

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId !== menuId || tab?.id == null) return
  let message
  let failed = false
  try {
    message = await sendToTingjian(info, tab)
  } catch (error) {
    message = error.message || unavailable
    failed = true
  }
  try {
    await chrome.scripting.executeScript({
      target: {tabId: tab.id},
      func: showToast,
      args: [message, failed]
    })
  } catch {
    // Chrome can revoke injection access while the request is in flight.
  }
})

function showToast(message, failed) {
  const toastId = 'tingjian-task-toast'
  document.getElementById(toastId)?.remove()
  const host = document.createElement('div')
  host.id = toastId
  Object.assign(host.style, {
    position: 'fixed',
    top: '24px',
    left: '50%',
    transform: 'translateX(-50%)',
    zIndex: '2147483647',
    width: 'max-content',
    maxWidth: 'min(34rem, calc(100vw - 32px))',
    pointerEvents: 'none'
  })
  const shadow = host.attachShadow({mode: 'closed'})
  const notice = document.createElement('div')
  notice.setAttribute('role', failed ? 'alert' : 'status')
  notice.lang = 'zh-CN'
  Object.assign(notice.style, {
    display: 'grid',
    gap: '4px',
    padding: '12px 16px',
    borderRadius: '12px',
    boxShadow: '0 6px 24px #0004',
    background: failed ? '#922f2b' : '#076652',
    color: 'white',
    textAlign: 'start',
    overflowWrap: 'anywhere',
    font: '400 1rem/1.5 system-ui, sans-serif'
  })
  shadow.append(notice)
  document.documentElement.append(host)
  if (failed) {
    const heading = document.createElement('strong')
    heading.textContent = '发送失败'
    notice.append(heading)
  }
  const detail = document.createElement('span')
  detail.textContent = message
  notice.append(detail)
  const duration = failed ? Math.max(8000, message.length * 180) : 4000
  setTimeout(() => host.remove(), duration)
}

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
    if (reply.ok && /^[0-9a-f]{24}$/.test(data.id)) return '听笺任务已添加'
    if (reply.status === 409 && data.duplicate) return '听笺已有这条任务'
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
