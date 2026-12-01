addEventListener('pb-fixture-rum', () => {
  const request = new XMLHttpRequest();
  request.open('POST', '/cdn-cgi/rum?fixture');
  request.onerror = () => {
    if (request.status === 0) document.documentElement.dataset.rumFailure = 'observed';
  };
  request.send('fixture');
}, {once: true});
