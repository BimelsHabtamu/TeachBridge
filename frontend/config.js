// Production vs local backend API URL.
// Before deploying to Vercel, replace YOUR_USERNAME with your PythonAnywhere username.
(function () {
  var host = window.location.hostname;
  var isLocal = !host || host === 'localhost' || host === '127.0.0.1';
  if (!window.TB_API_BASE) {
    window.TB_API_BASE = isLocal
      ? 'http://127.0.0.1:8000'
      : 'https://YOUR_USERNAME.pythonanywhere.com';
  }
})();
