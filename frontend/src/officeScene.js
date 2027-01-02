// The virtual office, drawn in code on a canvas. Agents only work, walk or react
// when App.jsx tells them to, so what you see always matches a real request.
// Between tasks they take the lift to the break floor; that is only for fun, never shown as work.

const W = 480, H = 240, K = 4 // one floor; the break floor is drawn straight below the work floor
const AISLE = 160, SPEED = 115 // units per second
const FONT = 'system-ui, sans-serif'

const CAST = {
  data: { x: 70, y: 114, skin: '#c98d62', hair: '#2b1d1a', top: '#3b82d6', trim: '#a9d0f7', style: 'plait' },
  investigator: { x: 192, y: 114, skin: '#a86f48', hair: '#1f1715', top: '#e0a020', trim: '#fff0c2', style: 'bun', glasses: true },
  checker: { x: 314, y: 114, skin: '#b87b50', hair: '#241a17', top: '#2f9e63', trim: '#c9f2d9', style: 'short', beard: true },
  manager: { x: 70, y: 208, skin: '#b9794f', hair: '#2a1a1c', top: '#7a55c7', trim: '#f4d58a', style: 'bun' },
  forecaster: { x: 192, y: 208, skin: '#8f5c3b', hair: '#33211b', top: '#1aa3ad', trim: '#c4f3f5', style: 'curly' },
  decision: { x: 314, y: 208, skin: '#c08358', hair: '#1c1413', top: '#d1495b', trim: '#ffd7dc', style: 'long' },
  marketer: { x: 432, y: 208, skin: '#a9704a', hair: '#1d1517', top: '#ef7d32', trim: '#ffe3c9', style: 'short' },
  operations: { x: 432, y: 114, skin: '#9c6340', hair: '#17110f', top: '#5b6ee1', trim: '#dfe3ff', style: 'short', glasses: true },
  analyst: { x: 432, y: 208, skin: '#b9794f', hair: '#1c1413', top: '#a8326e', trim: '#f4d58a', style: 'long', glasses: true },
  planner: { x: 432, y: 114, skin: '#c98d62', hair: '#33211b', top: '#7d9a2b', trim: '#fff0c2', style: 'plait' },
  answerer: { x: 432, y: 208, skin: '#b87b50', hair: '#2a1b18', top: '#b9603a', trim: '#f6efe0', style: 'curly', glasses: true },
  season: { x: 70, y: 208, skin: '#c08358', hair: '#2a1b18', top: '#2f9e63', trim: '#f4d58a', style: 'plait' },
  voice: { x: 192, y: 208, skin: '#a86f48', hair: '#1f1715', top: '#c94f7c', trim: '#ffd7e6', style: 'long' },
  sector: { x: 314, y: 208, skin: '#8f5c3b', hair: '#17110f', top: '#3b5fa8', trim: '#d6e4ff', style: 'short', beard: true, glasses: true },
  social: { x: 192, y: 208, skin: '#c08358', hair: '#2a1a1c', top: '#d1495b', trim: '#ffe3c9', style: 'long' },
  tester: { x: 192, y: 208, skin: '#b87b50', hair: '#2b1d1a', top: '#1aa3ad', trim: '#fff0c2', style: 'bun', glasses: true },
}

// The break floor. Everyone walks along HALL and straight up or down to a spot.
const LIFT = 156, HALL = H + 146
const SPOTS = [
  ['sofa', 46, 112, 'Good match!'], ['sofa', 78, 112, 'What a goal!'], ['beanbag', 122, 118, 'So comfy'],
  ['coffee', 206, 106, 'Coffee time', '#fff'], ['coffee', 236, 106, 'Smells good', '#fff'], ['food', 274, 106, 'Lunch!', '#f2b632'],
  ['snack', 322, 104, 'Snack time', '#ef7d32'], ['drink', 358, 104, 'Cold drink!', '#3b82d6'],
  ['arcade', 424, 108, 'High score!'], ['arcade', 462, 108, 'Next level!'],
  ['dining', 40, 184, 'Tasty!'], ['dining', 72, 184, 'Pass the salt'], ['dining', 150, 184, 'So good'], ['dining', 182, 184, 'Yum!'],
  ['pong', 260, 192, 'My serve!'], ['pong', 348, 192, 'Ready!'],
  ['pool', 408, 172, 'Nice shot!'], ['pool', 444, 172, 'My turn'],
].map(([kind, x, y, say, item]) => ({ kind, x, y: y + H, say, item }))

// Each floor has its own wall colours: top and bottom.
const WALLS = { 1: ['#dff0ee', '#c5e0dc'], 2: ['#e4f1d9', '#cbe2b8'], 3: ['#dfe6f7', '#c3cfec'], 4: ['#f7e6cf', '#ecd0a8'], 5: ['#e9e2f5', '#d3c6ea'], 6: ['#f5dfe3', '#ebc3cb'] }

// Eight desks, or ten or twelve narrower ones when the team is bigger. The analyst and Uttara take whichever desk is free.
function seat(id, team) {
  const { x, y } = CAST[id], wide = team.length > 8
  if (team.length > 10) return { x: id === 'answerer' || id === 'marketer' ? 358 : id === 'planner' || id === 'analyst' ? 438 : { 70: 42, 192: 121, 314: 200, 432: 279 }[x], y: id === 'answerer' ? 114 : y }
  if (id === 'answerer') return { x: wide ? 334 : x, y: team.includes('operations') ? 208 : 114 }
  if (id === 'analyst' && !wide) return { x, y: team.includes('marketer') ? 114 : 208 }
  return { x: !wide ? x : id === 'analyst' || id === 'planner' ? 428 : { 70: 52, 192: 146, 314: 240, 432: 334 }[x], y }
}

const makeCanvas = (w, h) => Object.assign(document.createElement('canvas'), { width: w, height: h })

const sprites = new Map()
function sprite(id, pose, step, blink) {
  const key = `${id}|${pose}|${step}|${blink}`
  if (sprites.has(key)) return sprites.get(key)
  const a = CAST[id]
  const raw = makeCanvas(28, 42), c = raw.getContext('2d')
  const r = (color, x, y, w, h) => { c.fillStyle = color; c.fillRect(x, y, w, h) }
  const dark = 'rgba(30,15,40,.2)'

  if (a.style === 'long') r(a.hair, 6, 8, 16, 18)
  if (a.style === 'plait') { r(a.hair, 19, 14, 4, 15); r('#f2b632', 19, 27, 4, 2) }

  const lift = pose === 'walk' ? step : 0 // legs
  r('#39415e', 9, 33, 4, lift === 1 ? 4 : 6); r('#39415e', 15, 33, 4, lift === 2 ? 4 : 6)
  r('#2a2233', 8, lift === 1 ? 37 : 38, 5, 2); r('#2a2233', 15, lift === 2 ? 37 : 38, 5, 2)

  r(a.top, 7, 21, 14, 13); r(dark, 7, 31, 14, 3) // body
  r(a.trim, 12, 21, 4, 2); r(a.trim, 13, 23, 2, 9)
  if (pose === 'cheer') {
    r(a.top, 3, 14, 4, 10); r(a.top, 21, 14, 4, 10); r(a.skin, 3, 11, 4, 3); r(a.skin, 21, 11, 4, 3)
  } else if (pose === 'type') {
    r(a.top, 4, 22, 4, 6); r(a.top, 20, 22, 4, 6)
    r(a.skin, 6, 27 + (step === 1 ? 1 : 0), 4, 3); r(a.skin, 18, 27 + (step === 2 ? 1 : 0), 4, 3)
  } else {
    r(a.top, 4, 22, 4, 8); r(a.top, 20, 22, 4, 8); r(a.skin, 4, 30, 4, 3); r(a.skin, 20, 30, 4, 3)
  }

  r(a.skin, 8, 7, 12, 13); r(a.skin, 7, 11, 14, 5); r(a.skin, 11, 19, 6, 3) // head
  r(dark, 11, 20, 6, 1)
  if (a.beard) { r(a.hair, 8, 16, 12, 4); r(a.hair, 7, 13, 1, 4); r(a.hair, 20, 13, 1, 4) }
  r(a.hair, 7, 5, 14, 5); r(a.hair, 8, 3, 12, 3) // hair
  if (a.style === 'bun') { r(a.hair, 10, 0, 8, 4); r(a.hair, 7, 9, 2, 3); r(a.hair, 19, 9, 2, 3) }
  if (a.style === 'curly') {
    r(a.hair, 5, 5, 4, 9); r(a.hair, 19, 5, 4, 9); r(a.hair, 9, 1, 4, 3); r(a.hair, 15, 1, 4, 3)
  }
  if (a.style === 'long' || a.style === 'plait') { r(a.hair, 6, 7, 3, 9); r(a.hair, 19, 7, 3, 9); r(a.hair, 9, 9, 5, 2) }
  if (a.style === 'short') r(a.hair, 14, 9, 6, 1)

  const eye = '#1d1420'
  if (blink) { r(eye, 10, 14, 2, 1); r(eye, 16, 14, 2, 1) } else {
    r('#fff', 10, 12, 3, 3); r('#fff', 15, 12, 3, 3); r(eye, 11, 12, 2, 3); r(eye, 15, 12, 2, 3)
  }
  if (a.glasses) {
    for (const x of [9, 15]) { r('#3a2b55', x, 11, 5, 1); r('#3a2b55', x, 15, 5, 1); r('#3a2b55', x, 11, 1, 5); r('#3a2b55', x + 4, 11, 1, 5) }
  }
  const lips = a.beard ? '#f6c9b5' : '#8a2f35'
  if (pose === 'cheer') { r(lips, 11, 16, 6, 1); r('#fff', 12, 17, 4, 1); r(lips, 12, 18, 4, 1) }
  else { r(lips, 11, 16, 1, 1); r(lips, 16, 16, 1, 1); r(lips, 12, 17, 4, 1) }
  if (!a.beard) { r('rgba(232,90,80,.4)', 8, 15, 2, 2); r('rgba(232,90,80,.4)', 18, 15, 2, 2) }

  const out = makeCanvas(30, 44), o = out.getContext('2d') // dark outline around the whole figure
  for (const [x, y] of [[0, 1], [2, 1], [1, 0], [1, 2]]) o.drawImage(raw, x, y)
  o.globalCompositeOperation = 'source-in'; o.fillStyle = '#34243f'; o.fillRect(0, 0, 30, 44)
  o.globalCompositeOperation = 'source-over'; o.drawImage(raw, 1, 1)
  sprites.set(key, out)
  return out
}

function drawRoom(c, team, number) {
  const [wall, low] = WALLS[number] ?? WALLS[1]
  const r = (color, x, y, w, h) => { c.fillStyle = color; c.fillRect(x, y, w, h) }
  r(wall, 0, 0, W, 66); r(low, 0, 48, W, 14); r('#fff', 0, 61, W, 5); r('#a9c4c0', 0, 65, W, 1)
  for (let y = 66, row = 0; y < H; y += 12, row++) { // wooden floor
    r(row % 2 ? '#e9c597' : '#edcba0', 0, y, W, 12); r('#dbb282', 0, y + 11, W, 1)
    for (let x = (row * 37) % 64; x < W; x += 64) r('#dbb282', x, y, 1, 12)
  }
  r('#7f9fce', 24, 145, W - 48, 30); r('#9db8de', 27, 148, W - 54, 24); r('#7f9fce', 30, 151, W - 60, 1); r('#7f9fce', 30, 168, W - 60, 1) // aisle rug
  for (const x of [28, 92, 348, 412]) { // windows
    r('#fff', x, 6, 40, 42); r('#a8dcf5', x + 3, 9, 34, 36); r('#fff', x + 7, 14, 10, 3); r('#fff', x + 10, 12, 5, 2)
    r('#7fa9c4', x + 3, 33, 6, 12); r('#6b97b5', x + 10, 27, 6, 18); r('#7fa9c4', x + 18, 35, 8, 10); r('#6b97b5', x + 28, 30, 6, 15)
    r('#fff', x + 19, 9, 2, 36); r('#fff', x - 2, 46, 44, 3)
  }
  c.fillStyle = 'rgba(255,250,215,.32)'
  for (const x of [28, 92, 348, 412]) {
    c.beginPath(); c.moveTo(x + 4, 66); c.lineTo(x + 36, 66); c.lineTo(x + 14, 142); c.lineTo(x - 26, 142); c.fill()
  }
  const plant = (x, y) => {
    r('rgba(60,30,20,.15)', x - 2, y + 24, 18, 3); r('#d9704a', x + 1, y + 14, 12, 11); r('#b9552f', x, y + 13, 14, 3)
    r('#3c9a57', x + 5, y, 4, 14); r('#4fb56d', x, y + 4, 5, 8); r('#4fb56d', x + 9, y + 3, 5, 8); r('#2f7f46', x + 3, y + 8, 8, 5)
  }
  plant(5, 60); plant(461, 60); plant(5, 200)
  const shelf = (y, x = 432) => { // an empty place gets a bookshelf
    r('rgba(60,30,20,.16)', x - 28, y + 28, 60, 4); r('#96602f', x - 28, y - 22, 58, 52); r('#6f4422', x - 25, y - 19, 52, 13); r('#6f4422', x - 25, y - 3, 52, 13); r('#6f4422', x - 25, y + 13, 52, 13)
    const books = ['#d1495b', '#3b82d6', '#f2b632', '#2f9e63', '#7a55c7', '#ef7d32', '#1aa3ad']
    for (let row = 0; row < 3; row++) for (let i = 0; i < 9; i++) r(books[(i * 3 + row * 2) % 7], x - 23 + i * 5, y - 17 + row * 16 + (i % 3), 4, 11 - (i % 3))
  }
  if (team.includes('sector')) for (const x of [70, 192, 314]) shelf(94, x) // the research library
  const rack = (x) => { // test machines, each with a row of lights
    r('rgba(60,30,20,.16)', x - 24, 124, 52, 4); r('#2c3046', x - 24, 72, 48, 54); r('#3d4259', x - 21, 75, 42, 48)
    for (let row = 0; row < 4; row++) { r('#17223b', x - 18, 78 + row * 11, 36, 8); for (let i = 0; i < 5; i++) r((i * 3 + row) % 7 ? '#8ff0c4' : '#ffd968', x - 15 + i * 6, 81 + row * 11, 3, 2) }
  }
  const phone = (x) => { // a big phone playing a reel
    r('rgba(60,30,20,.16)', x - 16, 122, 36, 4); r('#2a2233', x - 16, 68, 32, 56); r(x % 3 ? '#d1495b' : '#3b82d6', x - 13, 71, 26, 50); r('#fff', x - 4, 88, 3, 14); r('#fff', x - 1, 91, 3, 8); r('#fff', x + 2, 94, 3, 2); r('#fff', x - 10, 114, 14, 2)
  }
  const light = (x) => { r('#4a4358', x - 1, 90, 3, 34); r('#4a4358', x - 8, 123, 17, 3); r('#fff6d8', x - 11, 68, 23, 23); r('#e9d9b0', x - 6, 73, 13, 13) } // a ring light
  if (team.includes('social')) { phone(70); light(130); phone(192); light(254); phone(314); shelf(94); shelf(188); shelf(188, 314) } else if (team.includes('tester')) { [70, 192, 314, 432].forEach(rack); shelf(188, 314); shelf(188, 70); shelf(188) } else {
    const taken = team.map((id) => seat(id, team)).filter((s) => s.x > 400).map((s) => s.y)
    if (!taken.includes(114)) shelf(94)
    if (!taken.includes(208)) shelf(188)
  }

  lift(r, 0)
}

const lift = (r, y) => {
  r('#7d8798', LIFT - 17, y + 17, 34, 48); r('#aab4c4', LIFT - 14, y + 21, 28, 44); r('#7d8798', LIFT - 1, y + 21, 1, 44)
  r('#23283d', LIFT - 7, y + 11, 14, 6); r('#ffd968', LIFT - 2, y + 13, 4, 2)
}

function drawBreakFloor(c) {
  const r = (color, x, y, w, h) => { c.fillStyle = color; c.fillRect(x, y, w, h) }
  r('#f7dfc6', 0, 0, W, 66); r('#5a3a2a', 0, 0, W, 4); r('#f0c9a4', 0, 48, W, 14); r('#fff', 0, 61, W, 5); r('#cfa988', 0, 65, W, 1)
  r('#a5cbc2', 0, 66, W, H - 66)
  for (let y = 70; y < H; y += 12) for (let x = (y / 12) % 2 < 1 ? 6 : 14; x < W; x += 16) r('#97bfb5', x, y, 2, 2)
  r('#e8b04c', 14, 88, 130, 42); r('#f4cf86', 17, 91, 124, 36); r('#e8b04c', 21, 95, 116, 1); r('#e8b04c', 21, 123, 116, 1) // rug
  r('#23283d', 28, 8, 68, 40) // tv on the wall
  // coffee and food bar
  r('#6b4a35', 192, 8, 96, 14); r('#fff8ec', 196, 11, 24, 2); r('#ffd968', 196, 15, 16, 2); r('#fff8ec', 228, 11, 24, 2); r('#ffd968', 228, 15, 18, 2); r('#fff8ec', 260, 11, 22, 2); r('#ffd968', 260, 15, 14, 2)
  r('rgba(30,40,50,.18)', 190, 84, 104, 4); r('#d9dfe8', 190, 62, 100, 24); r('#eef2f7', 193, 66, 94, 17); r('#6b4a35', 188, 57, 104, 6); r('#c3cbd8', 239, 66, 1, 17)
  r('#3a3f58', 196, 34, 22, 23); r('#23283d', 199, 45, 16, 10); r('#d1495b', 199, 37, 3, 3); r('#8ff0c4', 204, 37, 3, 3); r('#c6ccd8', 196, 32, 22, 2); r('#fff', 204, 51, 5, 5)
  ;['#d1495b', '#fff', '#3b82d6', '#f2b632'].forEach((m, i) => r(m, 222 + i * 6, 52, 5, 5))
  r('#c6ccd8', 250, 52, 34, 5); r('#ef7d32', 252, 48, 8, 5); r('#4fb56d', 263, 48, 8, 5); r('#f2b632', 274, 48, 8, 5) // hot food
  // snack machine and cold drinks fridge
  for (const [x, body, dark, glow] of [[308, '#d1495b', '#a83345', '#fff3d6'], [344, '#3b82d6', '#2a62a8', '#d8f2ff']]) {
    r('rgba(30,40,50,.18)', x, 82, 32, 4); r(body, x, 18, 30, 66); r(dark, x + 26, 18, 4, 66); r(glow, x + 3, 30, 20, 40); r('#fff', x + 3, 21, 20, 6); r('#23283d', x + 3, 73, 20, 7)
    const goods = x === 308 ? ['#ef7d32', '#7a55c7', '#4fb56d', '#f2b632'] : ['#d1495b', '#1aa3ad', '#f2b632', '#2f9e63']
    for (let row = 0; row < 4; row++) { for (let i = 0; i < 4; i++) r(goods[(i + row) % 4], x + 4 + i * 5, 32 + row * 10, 3, 6); r(dark, x + 3, 38 + row * 10, 20, 1) }
  }
  const plant = (x, y) => {
    r('rgba(60,30,20,.15)', x - 2, y + 24, 18, 3); r('#d9704a', x + 1, y + 14, 12, 11); r('#b9552f', x, y + 13, 14, 3)
    r('#3c9a57', x + 5, y, 4, 14); r('#4fb56d', x, y + 4, 5, 8); r('#4fb56d', x + 9, y + 3, 5, 8); r('#2f7f46', x + 3, y + 8, 8, 5)
  }
  plant(3, 52); plant(108, 200); plant(218, 200); plant(462, 206)
  lift(r, 0)
}

// Break-floor furniture people sit in or stand behind, so each piece has its own depth.
function furniture(c, t, still, here) {
  const r = (color, x, y, w, h) => { c.fillStyle = color; c.fillRect(x, y + H, w, h) }
  const round = (color, x, y, w, h) => { c.fillStyle = color; c.beginPath(); c.ellipse(x, y + H, w, h, 0, 0, 7); c.fill() }
  const beat = still ? 0 : t, at = (kind) => here.filter((k) => k === kind).length
  const table = (x) => [199, () => {
    r('rgba(30,40,50,.18)', x - 34, 206, 70, 4); r('#96602f', x - 26, 188, 4, 20); r('#96602f', x + 22, 188, 4, 20); r('#d2955f', x - 34, 178, 68, 12); r('#b87a48', x - 34, 190, 68, 3)
    for (const d of [-16, 16]) { r('#fff', x + d - 6, 181, 12, 6); r('#ef7d32', x + d - 3, 182, 3, 3); r('#4fb56d', x + d + 1, 182, 3, 3) }
    r('#8fd3f0', x - 2, 178, 4, 8)
  }]
  const arcade = (x, body, dark) => [96, () => {
    r('rgba(30,40,50,.18)', x, 92, 28, 4); r(dark, x, 36, 26, 58); r(body, x + 2, 38, 22, 8); r('#ffd968', x + 5, 40, 16, 3); r('#17223b', x + 3, 48, 20, 18)
    const f = Math.floor(beat * 4)
    for (let i = 0; i < 4; i++) r('#8ff0c4', x + 5 + ((i * 5 + f) % 16), 50 + i * 2, 2, 2)
    r('#ff9a9a', x + 5 + Math.abs((f % 28) - 14), 62, 4, 2); r(body, x - 2, 68, 30, 6); r('#d1495b', x + 4, 66, 2, 3); r('#ffd968', x + 15, 69, 3, 2)
  }]
  return [
    [1, () => { // tv: a football match
      r('#3c9a57', 31, 11, 62, 34); r('#6fc487', 61, 11, 1, 34); r('#6fc487', 55, 22, 13, 1); r('#6fc487', 55, 33, 13, 1)
      for (let i = 0; i < 8; i++) r(i % 2 ? '#d1495b' : '#fff', 36 + i * 7 + Math.round(Math.sin(beat * 1.3 + i * 2) * 4), 15 + ((i * 9) % 24) + Math.round(Math.cos(beat + i) * 2), 2, 4)
      r('#fff', 61 + Math.round(Math.sin(beat * 1.7) * 24), 28 + Math.round(Math.cos(beat * 2.3) * 12), 2, 2)
    }],
    [98, () => { r('rgba(30,40,50,.18)', 24, 124, 78, 4); r('#4a66b8', 24, 84, 76, 26); r('#5f7dd3', 28, 87, 33, 20); r('#5f7dd3', 63, 87, 33, 20) }],
    [115, () => { r('#4a66b8', 24, 106, 76, 18); r('#6f8ce0', 30, 106, 31, 9); r('#6f8ce0', 63, 106, 31, 9); r('#3d56a0', 21, 98, 8, 26); r('#3d56a0', 95, 98, 8, 26) }],
    [104, () => round('#c94f7c', 122, 109, 17, 15)],
    [123, () => round('#e06a95', 122, 120, 19, 9)],
    arcade(388, '#7a55c7', '#5a3d9e'), arcade(428, '#ef7d32', '#b9552f'),
    table(56), table(166),
    [194, () => { // table tennis
      r('rgba(30,40,50,.18)', 276, 204, 58, 4); r('#2c3046', 280, 192, 3, 13); r('#2c3046', 326, 192, 3, 13)
      r('#1f6f8b', 274, 176, 60, 17); r('#fff', 274, 184, 60, 1); r('#fff', 274, 176, 60, 1); r('#fff', 274, 192, 60, 1); r('#e8eef5', 303, 170, 2, 21)
      const go = at('pong') === 2 && !still, k = go ? Math.abs(((t * 1.1) % 2) - 1) : 0.3
      r('#ffb03a', 276 + k * 54, go ? 178 - Math.abs(Math.sin(k * Math.PI * 2)) * 12 : 179, 3, 3)
    }],
    [190, () => { // pool table
      r('rgba(30,40,50,.18)', 392, 200, 70, 4); r('#6f4422', 396, 190, 5, 12); r('#6f4422', 452, 190, 5, 12); r('#96602f', 390, 166, 72, 26); r('#2f9e63', 394, 169, 64, 17)
      for (const [x, y] of [[394, 169], [425, 169], [455, 169], [394, 183], [425, 183], [455, 183]]) r('#17223b', x, y, 3, 3)
      const roll = at('pool') && !still ? Math.abs(Math.sin(t * 0.8)) : 0.2
      r('#fff', 402 + roll * 40, 176, 3, 3); r('#d1495b', 438, 173, 3, 3); r('#ffd968', 444, 178, 3, 3); r('#3b82d6', 434, 180, 3, 3); r('#23283d', 449, 174, 3, 3)
    }],
  ].map(([y, draw]) => [y + H, draw])
}

function drawDesk(c, a, id, t) {
  const r = (color, x, y, w, h) => { c.fillStyle = color; c.fillRect(x, y, w, h) }
  const x = a.x - 37, y = a.y - 11
  r('rgba(60,30,20,.16)', x + 2, y + 29, 74, 4)
  r('#b87a48', x, y, 74, 8); r('#d2955f', x, y, 74, 6); r('#e3ad7a', x, y, 74, 1)
  r('#96602f', x + 2, y + 8, 70, 22); r('#a86e3a', x + 3, y + 9, 68, 20)
  // screen, angled to the viewer's left of the agent
  const on = a.state === 'working'
  r('#3d4259', x + 9, y, 6, 3); r('#2c3046', x + 1, y - 15, 22, 15); r(on ? '#123b46' : '#59617f', x + 3, y - 13, 18, 11)
  if (on) for (let i = 0; i < 4; i++) r(i % 2 ? '#8ff0c4' : '#ffd968', x + 4 + i * 4, y - 3 - (3 + ((Math.floor(t * 6) + i * 3) % 7)), 3, 3 + ((Math.floor(t * 6) + i * 3) % 7))
  if (id === 'investigator') { r('#3d4259', x + 60, y - 6, 7, 1); r('#3d4259', x + 60, y, 7, 1); r('#3d4259', x + 59, y - 5, 1, 5); r('#bfe8f5', x + 60, y - 5, 7, 5); r('#3d4259', x + 67, y - 5, 1, 5); r('#96602f', x + 67, y + 1, 4, 2) }
  else if (id === 'manager') { r('#f2b632', x + 60, y - 4, 8, 5); r('#fff', x + 58, y - 9, 4, 6); r('#f58aa5', x + 63, y - 9, 3, 5); r('#4fb56d', x + 66, y - 7, 2, 3) }
  else if (id === 'checker') { r('#fff', x + 58, y - 2, 12, 6); r('#2f9e63', x + 61, y, 2, 2); r('#2f9e63', x + 63, y - 1, 3, 1) }
  else if (id === 'forecaster') { r('#fff', x + 58, y - 9, 13, 10); ['#1aa3ad', '#e0a020', '#d1495b'].forEach((b, i) => r(b, x + 60 + i * 3, y - 2 - i * 2, 2, 2 + i * 2)) }
  else if (id === 'operations') { r('#ffd968', x + 58, y - 4, 13, 4); r('#ffd968', x + 61, y - 7, 7, 3); r('#34243f', x + 60, y, 3, 1); r('#34243f', x + 66, y, 3, 1) }
  else if (id === 'marketer') { r('#ef7d32', x + 60, y - 7, 3, 6); r('#ffb27a', x + 63, y - 9, 5, 10); r('#34243f', x + 61, y - 1, 2, 3) }
  else if (id === 'planner') { r('#ffd968', x + 60, y - 10, 8, 7); r('#fff0c2', x + 62, y - 9, 3, 3); r('#9aa3b8', x + 62, y - 3, 4, 3) }
  else if (id === 'answerer') { r('#fff', x + 58, y - 11, 12, 10); r('#fff', x + 61, y - 1, 3, 2); r('#b9603a', x + 62, y - 9, 4, 1); r('#b9603a', x + 65, y - 8, 1, 2); r('#b9603a', x + 63, y - 6, 2, 1); r('#b9603a', x + 63, y - 4, 2, 1) }
  else if (id === 'analyst') { r('#34243f', x + 56, y - 12, 16, 12); r('#fff', x + 57, y - 11, 14, 10); ['#2a78d6', '#e34948', '#2a78d6', '#2a78d6'].forEach((b, i) => r(b, x + 58 + i * 3, y - 3 - [3, 2, 5, 6][i], 2, [4, 3, 6, 7][i])) }
  else if (id === 'season') { r('#ffd968', x + 59, y - 8, 8, 8); r('#fff', x + 63, y - 4, 9, 5) }
  else if (id === 'voice') { r('#fff', x + 57, y - 9, 13, 8); r('#fff', x + 60, y - 1, 3, 2); r('#c94f7c', x + 60, y - 7, 7, 1); r('#c94f7c', x + 60, y - 4, 5, 1) }
  else if (id === 'social') { r('#2a2233', x + 60, y - 11, 8, 13); r('#ef7d32', x + 61, y - 10, 6, 10); r('#fff', x + 63, y - 7, 2, 4); r('#fff', x + 65, y - 6, 1, 2) }
  else if (id === 'tester') { r('#fff', x + 58, y - 9, 11, 11); r('#2f9e63', x + 60, y - 7, 2, 2); r('#2f9e63', x + 60, y - 3, 2, 2); r('#9aa3b8', x + 63, y - 7, 5, 1); r('#9aa3b8', x + 63, y - 3, 5, 1) }
  else if (id === 'sector') { r('#3b82d6', x + 59, y - 9, 9, 9); r('#4fb56d', x + 61, y - 7, 4, 3); r('#4fb56d', x + 64, y - 3, 3, 2); r('#96602f', x + 62, y, 3, 2) }
  else { r('#fff', x + 61, y - 5, 6, 6); r('#d5dde6', x + 67, y - 4, 2, 3) }
}

// One person's head and shoulders, for lists of the team.
export function portrait(canvas, id) {
  canvas.width = canvas.height = 26
  canvas.getContext('2d').drawImage(sprite(id, 'stand', 0, false), -2, 1)
}

export function createOffice(canvas, team, onFloor, sign = {}, { breaks: mayRest = true } = {}) {
  canvas.width = W * K; canvas.height = H * K
  const c = canvas.getContext('2d')
  const room = makeCanvas(W * K, 2 * H * K), rc = room.getContext('2d')
  rc.scale(K, K); drawRoom(rc, team, sign.floor); rc.translate(0, H); drawBreakFloor(rc)
  const still = matchMedia('(prefers-reduced-motion: reduce)')
  const agents = Object.fromEntries(Object.entries(CAST).filter(([id]) => team.includes(id)).map(([id, look]) => [id, { ...look, ...seat(id, team) }]).map(([id, a]) =>
    [id, { ...a, id, name: '', state: 'idle', speech: '', until: 0, px: a.x, py: a.y, path: [], jobs: [], away: false, spot: null, item: null }]))
  let board = null, boardUntil = 0, last = performance.now(), raf = 0
  const WIDE = { x: W / 2, y: H / 2, z: 1, light: 0 }
  const cam = { ...WIDE }
  let floor = 'work', chosen = false // the view follows the team until the person picks a floor
  const show = (f) => { if (f !== floor) { floor = f; onFloor(f) } }

  // Film rules: the camera pushes in on whoever is working or carrying work,
  // the light follows, and it pulls back to the whole office when they finish.
  // (Approach learned from github.com/Moh4696/cinematic-skill, MIT.)
  function shot(now) {
    if (floor === 'break') return { ...WIDE, y: H * 1.5 }
    if (still.matches) return WIDE
    const boxes = Object.values(agents)
      .filter((a) => a.state === 'working' || a.jobs.length || (a.state === 'done' && now < a.until - 1000))
      .map((a) => [a.px - 44, a.py - 66, a.px + 44, a.py + 22])
    if (now < boardUntil) boxes.push([W / 2 - 70, 0, W / 2 + 70, 54])
    if (!boxes.length) return WIDE
    const [x0, y0] = [0, 1].map((i) => Math.min(...boxes.map((b) => b[i])))
    const [x1, y1] = [2, 3].map((i) => Math.max(...boxes.map((b) => b[i])))
    const z = Math.min(Math.max(Math.min(W / (x1 - x0 + 90), H / (y1 - y0 + 50)), 1), 1.75)
    const keep = (v, size) => Math.min(Math.max(v, size / 2 / z), size - size / 2 / z) // never show past the walls
    return { x: keep((x0 + x1) / 2, W), y: keep((y0 + y1) / 2, H), z, light: z > 1.05 ? 1 : 0, boxes }
  }

  function film(now, dt) {
    const to = shot(now), ease = 1 - Math.exp(-dt * 2.6)
    for (const k of ['x', 'y', 'z', 'light']) cam[k] += (to[k] - cam[k]) * ease
  }

  function spotlight() {
    if (cam.light < 0.02) return
    c.setTransform(1, 0, 0, 1, 0, 0)
    const cx = (W * K) / 2, cy = (H * K) / 2
    const g = c.createRadialGradient(cx, cy, 90 * K, cx, cy, 225 * K)
    g.addColorStop(0, 'rgba(52,28,60,0)'); g.addColorStop(1, `rgba(52,28,60,${0.5 * cam.light})`)
    c.fillStyle = g; c.fillRect(0, 0, W * K, H * K)
  }

  // Visitors stand on the side nearest to where they came from.
  const route = (from, to) => {
    const side = to.x >= from.x ? -48 : 48
    return [[from.px, AISLE], [to.x + side, AISLE], [to.x + side, to.y + 4]]
  }
  const next = (a) => {
    const job = a.jobs[0]
    a.away = true
    if (job) {
      const exit = a.px === a.x && a.py === a.y ? [[a.x + (job.to.x >= a.x ? 48 : -48), a.y]] : []
      const start = exit.length ? { ...a, px: exit[0][0] } : a
      a.path = [...exit, ...route(start, job.to)]
    } else {
      const side = a.px >= a.x ? 48 : -48
      a.path = [[a.px, AISLE], [a.x + side, AISLE], [a.x + side, a.y], [a.x, a.y]]
    }
  }

  function move(a, dt) {
    let left = SPEED * dt * (a.fast ? 3 : 1)
    while (a.path.length && left > 0) {
      const [tx, ty, ride] = a.path[0], d = ride ? 0 : Math.hypot(tx - a.px, ty - a.py)
      if (d <= left) { a.px = tx; a.py = ty; left -= d; a.path.shift() } else {
        a.px += ((tx - a.px) / d) * left; a.py += ((ty - a.py) / d) * left; left = 0
      }
    }
    if (a.away && !a.path.length) {
      if (a.spot) {
        const now = performance.now()
        if (!a.leave) Object.assign(a, { leave: now + 7000 + Math.random() * 8000, speech: a.spot.say, until: now + 2200, item: a.spot.item ?? a.item })
        else if (now > a.leave) moveOn(a)
      } else if (a.jobs.length) { a.speech = ''; a.jobs.shift().arrived(); next(a) } else a.away = a.fast = false
    }
  }

  // Break time: when nobody has work, people take the lift down, a few at a time.
  let nextBreak = performance.now() + 1500
  const any = (xs) => xs[Math.floor(Math.random() * xs.length)]
  const side = (a) => a.x + (a.x > 400 ? -48 : 48)
  const resting = (a) => a.spot && a.leave > 0
  const isFree = (s) => !Object.values(agents).some((a) => a.spot === s)
  const sit = (a, s) => Object.assign(a, { away: true, spot: s, leave: 0, speech: '', until: 0 })
  function breaks(now) {
    const list = Object.values(agents)
    if (!mayRest || still.matches || list.some((a) => a.state === 'working' || a.jobs.length)) { nextBreak = now + 5000; return }
    if (!chosen && list.filter((a) => a.py > H).length >= Math.min(3, list.length)) show('break')
    const desks = list.filter((a) => !a.away)
    if (now < nextBreak || desks.length < Math.min(2, list.length)) return
    nextBreak = now + 1300
    const s = any(SPOTS.filter((x) => isFree(x) && (x.kind !== 'pong' || list.length > 1)))
    const both = s.kind === 'pong' ? SPOTS.filter((x) => x.kind === 'pong' && isFree(x)) : [s] // table tennis needs two
    both.forEach((spot) => {
      const a = any(desks.filter((d) => !d.away))
      if (a) { sit(a, spot); a.path = [[side(a), a.y], [side(a), 72], [LIFT, 72], [LIFT, H + 72, 'lift'], [LIFT, HALL], [spot.x, HALL], [spot.x, spot.y]] }
    })
  }
  function moveOn(a) { // to another spot, or back to the desk
    const from = a.spot
    if (['sofa', 'dining', 'beanbag'].includes(from.kind)) a.item = null
    const open = SPOTS.filter((s) => isFree(s) && s.kind !== from.kind && (s.kind !== 'pong' || SPOTS.some((x) => x.kind === 'pong' && !isFree(x))))
    const seats = open.filter((s) => s.kind === 'dining' || s.kind === 'sofa')
    if (Math.random() < 0.75 && open.length) {
      const s = any(a.item && seats.length ? seats : open)
      sit(a, s); a.path = [[from.x, HALL], [s.x, HALL], [s.x, s.y]]
    } else {
      a.spot = null; a.item = null
      a.path = [[from.x, HALL], [LIFT, HALL], [LIFT, H + 72], [LIFT, 72, 'lift'], [side(a), 72], [side(a), a.y], [a.x, a.y]]
    }
  }

  function text(s, x, y, size, color, align = 'center', weight = 700) {
    c.font = `${weight} ${size}px ${FONT}`; c.textAlign = align; c.textBaseline = 'middle'; c.fillStyle = color
    c.fillText(s, x, y)
  }

  function drawBoard() {
    const x = W / 2 - 66, y = 4, w = 132, h = 46
    c.fillStyle = '#34405e'; c.fillRect(x - 3, y - 3, w + 6, h + 6)
    c.fillStyle = '#17223b'; c.fillRect(x, y, w, h)
    if (!board) {
      text(`Floor ${sign.floor}`, x + w / 2, y + 17, 15, '#e8eefc', 'center', 800)
      return text(sign.name, x + w / 2, y + 34, 10, '#c5d0ea', 'center', 500)
    }
    if (board.title) {
      text(board.title, x + w / 2, y + 17, 15, board.bad ? '#ff9a9a' : '#8ff0c4', 'center', 800)
      return text(board.sub, x + w / 2, y + 34, 10, '#c5d0ea', 'center', 500)
    }
    const bad = board.bad
    text(`${board.pct > 0 ? '+' : ''}${board.pct}%`, x + 6, y + 18, 17, bad ? '#ff9a9a' : '#8ff0c4', 'left', 800)
    text(board.name.length > 14 ? `${board.name.slice(0, 13)}…` : board.name, x + 6, y + 35, 9, '#c5d0ea', 'left', 500)
    const max = Math.max(...board.values, 1), step = 50 / board.values.length
    board.values.forEach((v, i) => {
      const bh = Math.max(1, (v / max) * 36)
      c.fillStyle = i === board.values.length - 1 ? (bad ? '#ff9a9a' : '#8ff0c4') : '#6ea8f0'
      c.fillRect(x + 78 + i * step, y + 41 - bh, step - 2, bh)
    })
  }

  function drawAgent(a, t, now) {
    const walking = a.path.length > 0 && !still.matches
    const moving = still.matches ? 0 : 1
    let pose = 'stand', step = 0, hop = 0
    const here = resting(a) && !walking ? a.spot.kind : ''
    if (['pong', 'arcade', 'pool', 'dining'].includes(here)) { pose = 'type'; step = moving * (1 + (Math.floor(t * (here === 'dining' ? 2 : 5) + a.x) % 2)) }
    else if (walking) { pose = 'walk'; step = 1 + (Math.floor(t * 8) % 2) }
    else if (a.state === 'working') { pose = 'type'; step = moving * (1 + (Math.floor(t * 7) % 2)) }
    else if (a.state === 'done' && now < a.until && !a.away) { pose = 'cheer'; hop = moving * Math.abs(Math.sin(t * 9)) * 3 }
    const blink = moving && (t + a.x / 40) % 3.6 < 0.14
    const x = Math.round(a.px) - 15, y = Math.round(a.py - hop) - 41
    if (a.away && !['sofa', 'beanbag', 'dining', 'pool'].includes(here)) { c.fillStyle = 'rgba(60,30,20,.18)'; c.fillRect(x + 6, Math.round(a.py) - 1, 18, 3) }
    c.drawImage(sprite(a.id, pose, step, blink), x, y)
    if (a.item && here !== 'dining') { c.fillStyle = '#34243f'; c.fillRect(x + 20, y + 25, 7, 7); c.fillStyle = a.item; c.fillRect(x + 21, y + 26, 5, 5) } // coffee, food or a cold drink
    if (a.away && a.jobs.length) { // the work being carried
      c.fillStyle = '#34243f'; c.fillRect(x + 8, y + 25, 14, 12); c.fillStyle = '#fff'; c.fillRect(x + 9, y + 26, 12, 10)
      c.fillStyle = a.top; c.fillRect(x + 11, y + 28, 8, 1); c.fillRect(x + 11, y + 30, 8, 1); c.fillRect(x + 11, y + 32, 5, 1)
    }
  }

  function bubble(a, size) {
    c.font = `600 ${size}px ${FONT}`
    const w = c.measureText(a.speech).width + 10, h = size + 6
    const x = Math.min(Math.max(a.px - w / 2, 2), W - w - 2), y = a.py - 45 - h
    const edge = a.state === 'error' ? '#c22f3f' : '#34243f'
    c.fillStyle = edge; c.beginPath(); c.roundRect(x - 1, y - 1, w + 2, h + 2, 4); c.fill()
    c.beginPath(); c.moveTo(a.px - 4, y + h); c.lineTo(a.px + 4, y + h); c.lineTo(a.px, y + h + 5); c.fill()
    c.fillStyle = '#fff'; c.beginPath(); c.roundRect(x, y, w, h, 3); c.fill()
    text(a.speech, x + w / 2, y + h / 2 + 0.5, size, edge, 'center', 600)
  }

  function frame(now) {
    const dt = Math.min((now - last) / 1000, 0.1), t = now / 1000
    last = now
    const list = Object.values(agents)
    breaks(now)
    list.forEach((a) => move(a, dt))
    film(now, dt)
    const zoom = K * cam.z
    c.setTransform(zoom, 0, 0, zoom, (W * K) / 2 - cam.x * zoom, (H * K) / 2 - cam.y * zoom)
    c.imageSmoothingEnabled = false
    c.drawImage(room, 0, 0, W, 2 * H)
    drawBoard()
    // Draw from back to front so people pass correctly behind and in front of desks.
    const layers = list.flatMap((a) => [[a.py, () => drawAgent(a, t, now)], [a.y + 1, () => drawDesk(c, a, a.id, t)]])
    layers.push(...furniture(c, t, still.matches, list.filter((a) => resting(a) && !a.path.length).map((a) => a.spot.kind)))
    layers.sort((p, q) => p[0] - q[0]).forEach(([, draw]) => draw())
    const scale = ((canvas.clientWidth || W) / W) * cam.z // keep words readable on small screens
    const size = Math.min(Math.max(9, 11 / scale), 13)
    list.forEach((a) => {
      c.fillStyle = '#fff8ec'; c.beginPath(); c.roundRect(a.x - 32, a.y + 0.5, 64, 15, 2); c.fill()
      c.fillStyle = a.top; c.fillRect(a.x - 32, a.y + 14, 64, 1.5)
      c.font = `700 ${size}px ${FONT}`
      text(a.name, a.x, a.y + 7.5, Math.min(size, (size * 60) / c.measureText(a.name).width), '#34243f') // long names shrink to fit
    })
    list.forEach((a) => { if (a.speech && (a.state === 'working' || now < a.until)) bubble(a, Math.min(size, 11)) })
    spotlight()
    raf = requestAnimationFrame(frame)
  }
  raf = requestAnimationFrame(frame)

  const say = (id, state, speech, ms = 0) => Object.assign(agents[id], { state, speech, until: performance.now() + ms })
  return {
    names: (map) => Object.entries(map).forEach(([id, n]) => { if (agents[id]) agents[id].name = n }),
    working: (id, speech) => say(id, 'working', speech),
    done: (id, speech) => say(id, 'done', speech, 2600),
    error: (id, speech) => say(id, 'error', speech, 8000),
    board: (b) => { board = b; boardUntil = b ? performance.now() + 1500 : 0 },
    reset: () => Object.values(agents).forEach((a) => {
      a.jobs.forEach((j) => j.arrived())
      Object.assign(a, { state: 'idle', speech: '', until: 0, px: a.x, py: a.y, path: [], jobs: [], away: false, spot: null, item: null, fast: false })
    }),
    // Call everyone back to their desks before work starts (2.5 s at most).
    gather: () => new Promise((ready) => {
      chosen = false; show('work')
      const out = Object.values(agents).filter((a) => a.away)
      out.forEach((a) => {
        Object.assign(a, { fast: true, spot: null, item: null, speech: '' })
        if (a.py > H) { a.px = LIFT; a.py = 72 } // they step out of the lift
        a.path = [[side(a), a.py], [side(a), a.y], [a.x, a.y]]
      })
      if (!out.length) return ready()
      const end = performance.now() + 2500
      const wait = setInterval(() => { if (!out.some((a) => a.away) || performance.now() > end) { clearInterval(wait); ready() } }, 60)
    }),
    // Walk the work over. Resolves on arrival (or after 4 s if the tab is hidden).
    handOff: (from, to) => new Promise((arrived) => {
      if (still.matches) return arrived()
      setTimeout(arrived, 4000)
      const a = agents[from]
      a.jobs.push({ to: agents[to], arrived })
      if (a.jobs.length === 1) next(a)
    }),
    floor: (f) => { chosen = true; show(f) },
    stop: () => cancelAnimationFrame(raf),
  }
}
