(function () {
  var saved = null
  try {
    saved = window.localStorage.getItem('twiggy.theme')
  } catch {
    saved = null
  }
  var system = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  document.documentElement.dataset.theme = saved === 'dark' || saved === 'light' ? saved : system
})()
