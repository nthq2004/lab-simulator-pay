// 访问人次统计：每次页面访问都向 Worker 上报一次（总访问 +1、今日访问 +1）
// 首页用 <span id="visitTotal"> / <span id="visitToday"> 显示数字
(function () {
  try {
    fetch('https://pay.wangaijun.click/api/visit', { method: 'POST', cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d || !d.success) return;
        var t = document.getElementById('visitTotal');
        var td = document.getElementById('visitToday');
        if (t) t.textContent = d.total;
        if (td) td.textContent = d.today;
      })
      .catch(function () { /* 离线或接口不可用时静默 */ });
  } catch (e) { /* ignore */ }
})();
