// Keep long requests in a normal extension window, which survives losing focus.
// A Manifest V3 service worker can terminate while waiting for a slow fetch.
chrome.action.onClicked.addListener((tab) => {
  if (!Number.isInteger(tab.id)) return;
  chrome.windows.create({
    url: chrome.runtime.getURL(`control.html?tab=${tab.id}`),
    type: "popup",
    width: 360,
    height: 690,
  });
});
