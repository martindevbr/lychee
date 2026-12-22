// Keeps an open board current: the server says over a WebSocket when it changed, and the page
// asks for the columns again. Without scripts the board still works with a reload.
const board = document.querySelector('#board');
if (board) {
  const url = '/boards/' + board.dataset.board;
  const here = document.querySelector('#here');
  const refresh = async () => {
    const answer = await fetch(url + '/columns');
    if (answer.ok && !location.search) board.innerHTML = await answer.text();
  };
  const connect = () => {
    const ws = new WebSocket(location.origin.replace('http', 'ws') + url + '/live');
    ws.onmessage = e => {
      const news = JSON.parse(e.data);
      if (news.changed) refresh();
      else here.textContent = 'Looking now: ' + news.here.join(', ') + '.';
    };
    ws.onclose = () => {
      here.textContent = '';
      setTimeout(() => { refresh().catch(() => {}); connect(); }, 2000);
    };
  };
  connect();
}
