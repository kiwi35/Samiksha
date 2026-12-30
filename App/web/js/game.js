// Stone, paper, scissors for the loading screen. Runs only in the browser.
import { $, $$ } from './ui.js';

const HANDS = ['✊', '✋', '✌️'];
const OUTCOME = { win: 'You win', lose: 'Computer wins', draw: 'Draw' };

export function createGame() {
  const arena = $('#arena');
  const you = $('.hand.you');
  const cpu = $('.hand.cpu');
  const result = $('#game-result');
  let score = { win: 0, lose: 0, draw: 0 };
  let busy = false;
  let rounds = 0;
  let timer;

  const showScore = () => Object.entries(score).forEach(([key, value]) => { $(`#score-${key}`).textContent = value; });

  function reset() {
    clearTimeout(timer);
    busy = false;
    score = { win: 0, lose: 0, draw: 0 };
    arena.className = 'arena';
    you.textContent = HANDS[0];
    cpu.textContent = HANDS[0];
    result.textContent = 'Pick one';
    showScore();
  }

  function play(choice) {
    if (busy) return;
    busy = true;
    rounds += 1;
    arena.className = 'arena';
    void arena.offsetWidth; // restarts the shake
    arena.classList.add('shaking');
    you.textContent = HANDS[0];
    cpu.textContent = HANDS[0];
    result.textContent = 'Ready…';
    timer = setTimeout(() => {
      const pick = Math.floor(Math.random() * 3);
      // 0 stone, 1 paper, 2 scissors: each one beats the one before it
      const outcome = choice === pick ? 'draw' : (choice - pick + 3) % 3 === 1 ? 'win' : 'lose';
      you.textContent = HANDS[choice];
      cpu.textContent = HANDS[pick];
      arena.className = `arena ${outcome}`;
      result.textContent = OUTCOME[outcome];
      score[outcome] += 1;
      showScore();
      busy = false;
    }, 430);
  }

  $$('.choices button').forEach((b) => { b.onclick = () => play(Number(b.dataset.choice)); });
  $('#game-reset').onclick = reset;
  document.addEventListener('keydown', (event) => {
    if (!$('#loading').hidden && ['1', '2', '3'].includes(event.key)) play(Number(event.key) - 1);
  });

  return {
    newWait() { rounds = 0; },
    get played() { return rounds > 0; },
  };
}
