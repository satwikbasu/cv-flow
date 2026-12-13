// Put the download button for this computer first. No data leaves the page.
var ua = navigator.userAgent, d = document.documentElement;
d.dataset.os = /Android|iPhone|iPad/.test(ua) ? "mobile" : /Windows/.test(ua) ? "windows" : /Linux|X11/.test(ua) ? "linux" : "";
