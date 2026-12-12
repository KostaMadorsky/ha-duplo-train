// DUPLO train cab card. Shipped with the duplo_train integration, which serves
// and registers it. One card controls one train, picked by device.
//   type: custom:duplo-train-card
//   device: <device id>
(() => {
  const DOMAIN = 'duplo_train';
  const LIGHTS = {
    off: '#3a3f47', white: '#ffffff', green: '#3ddc63', yellow: '#ffd21f',
    light_blue: '#7fd8ff', dark_blue: '#3d6bff', purple: '#9b5cf6', purple_pink: '#d65db1',
    light_pink: '#ffb3c7', red_pink: '#ff4f81', red: '#ff3030',
  };
  const TILES = {
    lights: ['Lights', '#f4f3f0', '#1f3a6e', 'M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z'],
    stop: ['Stop', '#c8102e', '#fff', 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM5.6 18.4L18.4 5.6'],
    house: ['House', '#f07f7a', '#fff', 'M4 11l8-7 8 7v9H4zM10 14h4v4h-4z'],
    tree: ['Tree', '#9bcb3c', '#fff', 'M12 21v-8M8 13l4-3M12 3a5 5 0 0 0-4.8 6.4A4 4 0 0 0 9 17h6a4 4 0 0 0 1.8-7.6A5 5 0 0 0 12 3z'],
    star: ['Star', '#8467f2', '#fff', 'M12 3l2.7 5.6 6.1.8-4.5 4.2 1.1 6.1L12 16.8 6.6 19.7l1.1-6.1L3.2 9.4l6.1-.8z'],
    clock: ['Clock', '#e8573a', '#fff', 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM12 7v5h4'],
    wrench: ['Wrench', '#f6b21b', '#fff', 'M14.7 6.3a4 4 0 0 0-5.4 5.4L3.5 17.5l3 3 5.8-5.8a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.5-.5-.5-2.5z'],
    lightning: ['Lightning', '#2f9a4f', '#fff', 'M13 2L4 14h7l-1 8 9-12h-7z'],
    water: ['Water', '#1e86e0', '#fff', 'M12 3c3.5 4.5 6 7.7 6 11a6 6 0 0 1-12 0c0-3.3 2.5-6.5 6-11z'],
    unknown: ['Unknown', '#5b616b', '#fff', 'M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14M12 17.5v.5'],
  };

  // Finds this device's entities by domain, translation key and device class.
  function findEntities(hass, deviceId) {
    const found = {};
    for (const entry of Object.values(hass.entities || {})) {
      if (entry.device_id !== deviceId || entry.platform !== DOMAIN) continue;
      const id = entry.entity_id;
      const domain = id.split('.')[0];
      const cls = hass.states[id]?.attributes?.device_class;
      const key = entry.translation_key;
      if (domain === 'number') found[key === 'volume' ? 'volume' : 'speed'] = id;
      else if (domain === 'select') found.light = id;
      else if (domain === 'event') found.tile = id;
      else if (domain === 'switch') found.control = id;
      else if (domain === 'button' && key) found[key] = id;
      else if (domain === 'binary_sensor') found[cls === 'battery' ? 'batteryLow' : 'connected'] = id;
      else if (domain === 'sensor') {
        if (cls === 'battery') found.battery = id;
        else if (cls === 'voltage') found.voltage = id;
        else if (key === 'last_tile') found.lastTile = id;
        else if (key === 'motor') found.motor = id;
        else if (key === 'measured_speed') found.measured = id;
      }
    }
    return found;
  }

  function trainDevices(hass) {
    const ids = new Set(Object.values(hass.entities || {})
      .filter((e) => e.platform === DOMAIN && e.device_id).map((e) => e.device_id));
    return [...ids];
  }

  const STEP = 5;          // throttle and step-button increment, %
  const SEND_MS = 200;     // at most one speed command per this while dragging
  const HOLD_MS = 1500;    // ignore the train's reports this long after a local change
  const HISTORY_DAYS = 7;  // how far back to look for earlier tiles

  const num = (hass, id) => {
    const v = parseFloat(hass.states[id]?.state);
    return Number.isFinite(v) ? v : null;
  };

  const STYLE = `
    :host { display: block; }
    ha-card { overflow: hidden; background: #1b2027; color: #e9e6df; border-radius: 18px;
      font-family: var(--ha-font-family-body, Inter, system-ui, sans-serif); }
    .roof { background: linear-gradient(#ffd84a, #f2bd17); height: 14px; }
    .head { display: flex; align-items: center; gap: 12px; padding: 14px 18px 10px; }
    .plate { flex: 1; min-width: 0; background: linear-gradient(#d9b56a, #b88f3e); color: #3a2a0c;
      border-radius: 8px; padding: 6px 12px; font-weight: 700; letter-spacing: .5px;
      box-shadow: inset 0 1px 0 #f3dca4, inset 0 -2px 0 #8c6a2a;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .lamps { display: flex; gap: 10px; align-items: center; font-size: 11px; color: #a9b0ba; }
    .lamp { display: flex; flex-direction: column; align-items: center; gap: 3px; width: 44px; }
    .led { width: 14px; height: 14px; border-radius: 50%; background: #3a3f47;
      box-shadow: inset 0 -2px 3px rgba(0,0,0,.5); }
    .led.on.green { background: #3ddc63; box-shadow: 0 0 10px #3ddc63; }
    .led.on.amber { background: #ffb020; box-shadow: 0 0 10px #ffb020; }
    .led.on.red { background: #ff3b30; box-shadow: 0 0 10px #ff3b30; }
    .led.blink { animation: blink 1s steps(2, start) infinite; }
    @keyframes blink { to { visibility: hidden; } }
    .console { display: grid; grid-template-columns: minmax(0, 1fr) 128px; gap: 14px; padding: 4px 18px 14px; }
    .left { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
    .dial { background: radial-gradient(circle at 50% 70%, #2b323c, #15191f); border-radius: 14px;
      padding: 8px 8px 4px; box-shadow: inset 0 2px 8px rgba(0,0,0,.6);
      display: flex; flex-direction: column; justify-content: center; flex: 1; }
    .dial svg { width: 100%; height: auto; display: block; }
    .readout { display: flex; justify-content: center; gap: 14px; flex-wrap: wrap; padding-bottom: 6px;
      font: 600 13px/1.3 ui-monospace, Menlo, Consolas, monospace; color: #9fe6b0; }
    .readout span { white-space: nowrap; }
    .throttle { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px;
      background: #14181d; border-radius: 14px; padding: 10px 0; box-shadow: inset 0 2px 8px rgba(0,0,0,.6); }
    .step { width: 100px; height: 60px; border-radius: 16px; font-size: 26px; font-weight: 800; line-height: 1;
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; }
    .step small { font-size: 10px; letter-spacing: 1px; }
    .step.up { background: linear-gradient(#3ddc63, #23964a); color: #062b12; box-shadow: 0 3px 0 #145c2c; }
    .step.down { background: linear-gradient(#ff9a6c, #d8612f); color: #3a1300; box-shadow: 0 3px 0 #7d3514; }
    .step:active:not(:disabled) { transform: translateY(2px); box-shadow: 0 1px 0 rgba(0,0,0,.6); }
    .slot { position: relative; height: 272px; width: 84px; display: flex; justify-content: center; }
    .slot::before { content: ''; position: absolute; top: 6px; bottom: 6px; left: 50%; width: 12px;
      margin-left: -6px; border-radius: 5px; background: #07090b; box-shadow: inset 0 1px 3px #000; }
    .slot::after { content: ''; position: absolute; left: 4px; right: 4px; top: 50%; height: 2px; background: #59606b; }
    input.lever { -webkit-appearance: none; appearance: none; writing-mode: vertical-lr; direction: rtl;
      width: 84px; height: 272px; margin: 0; background: transparent; position: relative; z-index: 1; cursor: grab;
      touch-action: none; }
    input.lever::-webkit-slider-runnable-track { background: transparent; width: 84px; }
    input.lever::-moz-range-track { background: transparent; }
    /* Throttle handle: a steel grip with ridges and a yellow index line, shaded like a cylinder. */
    input.lever::-webkit-slider-thumb { -webkit-appearance: none; width: 84px; height: 60px; border-radius: 16px;
      border: 2px solid #101317; box-sizing: border-box; background: var(--grip);
      box-shadow: 0 5px 0 #0b0d10, 0 8px 14px rgba(0,0,0,.7), inset 0 2px 0 rgba(255,255,255,.55); }
    input.lever::-moz-range-thumb { width: 84px; height: 60px; border-radius: 16px; border: 2px solid #101317;
      box-sizing: border-box; background: var(--grip); box-shadow: 0 5px 0 #0b0d10, 0 8px 14px rgba(0,0,0,.7); }
    input.lever {
      --grip:
        linear-gradient(to bottom, transparent 44%, #111 44%, #111 46%, #ffd21f 46%, #ffd21f 54%, #111 54%, #111 56%, transparent 56%),
        repeating-linear-gradient(to bottom, rgba(255,255,255,.35) 0 2px, rgba(0,0,0,.28) 2px 6px),
        linear-gradient(to right, #2c3138 0%, #7d8792 14%, #dfe4ea 38%, #f7f9fb 48%, #b4bcc6 64%, #59626d 86%, #23272d 100%);
    }
    input.lever:active { cursor: grabbing; }
    input.lever:disabled { cursor: not-allowed; }
    input.lever:disabled { --grip:
        linear-gradient(to bottom, transparent 46%, #6b5a1c 46%, #6b5a1c 54%, transparent 54%),
        repeating-linear-gradient(to bottom, rgba(255,255,255,.12) 0 2px, rgba(0,0,0,.25) 2px 6px),
        linear-gradient(to right, #262a30, #4d545d 45%, #2a2e34); }
    .buttons { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; padding: 0 18px 14px; }
    button { font: inherit; border: 0; cursor: pointer; -webkit-tap-highlight-color: transparent; }
    button:disabled { cursor: not-allowed; opacity: .45; }
    .big { height: 64px; border-radius: 32px; font-weight: 800; font-size: 17px; letter-spacing: 1px;
      display: flex; align-items: center; justify-content: center; gap: 8px; }
    .big svg { width: 24px; height: 24px; flex: none; }
    .stop { background: radial-gradient(circle at 50% 35%, #ff5a4f, #b3140c); color: #fff;
      box-shadow: 0 4px 0 #6d0b06, 0 6px 12px rgba(0,0,0,.5); }
    .horn { background: radial-gradient(circle at 50% 35%, #ffe066, #d9a400); color: #3a2a00;
      box-shadow: 0 4px 0 #8a6800, 0 6px 12px rgba(0,0,0,.5); }
    .big:active:not(:disabled) { transform: translateY(3px); box-shadow: 0 1px 0 rgba(0,0,0,.6); }
    .section { padding: 0 18px 14px; }
    .title { font-size: 11px; font-weight: 700; letter-spacing: 1px; color: #a9b0ba; margin-bottom: 8px; }
    .colours-wrap { container-type: inline-size; }
    .colours { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 8px; justify-items: center; }
    @container (min-width: 470px) { .colours { grid-template-columns: repeat(11, minmax(0, 1fr)); gap: 6px; } }
    .colour { width: 100%; max-width: 52px; aspect-ratio: 1; padding: 0; border-radius: 50%; border: 3px solid #2b313a; background: var(--c);
      box-shadow: inset 0 -4px 6px rgba(0,0,0,.35); }
    .colour.selected { border-color: #ffd84a; box-shadow: 0 0 12px var(--c), inset 0 -4px 6px rgba(0,0,0,.35); }
    .colour.off { background: repeating-linear-gradient(45deg, #3a3f47 0 6px, #2b3038 6px 12px); }
    .info { display: grid; grid-template-columns: minmax(186px, 1fr) minmax(0, 1fr); gap: 12px; padding: 0 18px 14px; }
    .panel { background: #14181d; border-radius: 14px; padding: 12px; box-sizing: border-box;
      box-shadow: inset 0 2px 8px rgba(0,0,0,.6); }
    .battery { display: flex; flex-direction: column; gap: 10px; }
    .cell { height: 30px; margin-right: 6px; border: 2px solid #59606b; border-radius: 5px; padding: 2px; position: relative; }
    .cell::after { content: ''; position: absolute; right: -8px; top: 8px; width: 5px; height: 12px;
      background: #59606b; border-radius: 0 2px 2px 0; }
    .charge { height: 100%; border-radius: 2px; background: #3ddc63; width: 0; }
    .big-number { font: 700 24px/1 ui-monospace, Menlo, Consolas, monospace; }
    .sub { font-size: 12px; color: #a9b0ba; margin-top: 8px; }
    .tiles-panel { container-type: inline-size; }
    .tiles { display: flex; align-items: center; justify-content: center; gap: 8px; }
    @container (max-width: 154px) { .history .pill:first-child { display: none; } }
    .history { display: flex; justify-content: flex-end; align-items: center; gap: 5px; min-width: 0; overflow: hidden; }
    .pill { width: 22px; height: 50px; border-radius: 10px; display: flex; align-items: flex-end;
      justify-content: center; padding-bottom: 6px; box-sizing: border-box; flex: none; background: #2b313a; }
    .pill svg { width: 14px; height: 14px; fill: none; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
    .history .pill { opacity: .8; }
    .history .pill.empty { opacity: .35; }
    .pill.latest { width: 40px; height: 80px; border-radius: 16px; padding-bottom: 10px;
      box-shadow: 0 0 0 3px #ffd84a, 0 0 16px rgba(255,216,74,.45); margin: 3px 3px 3px 4px; }
    .pill.latest svg { width: 24px; height: 24px; }
    .latest-info { text-align: center; margin-top: 8px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .tile-name { font-weight: 800; font-size: 16px; }
    .tile-when { display: inline; margin: 0; }
    .foot { display: flex; align-items: center; justify-content: space-between; gap: 12px;
      padding: 10px 18px 16px; border-top: 1px solid #2b313a; font-size: 13px; color: #c9ced6; }
    .switch { width: 64px; height: 36px; border-radius: 18px; background: #3a3f47; position: relative; flex: none; }
    .switch::after { content: ''; position: absolute; top: 4px; left: 4px; width: 28px; height: 28px; border-radius: 50%;
      background: #d9dde3; transition: left .15s; }
    .switch.on { background: #2f9a4f; } .switch.on::after { left: 32px; }
    .gear { width: 44px; height: 44px; border-radius: 50%; padding: 0; flex: none; background: #2b313a; color: #c9ced6;
      display: flex; align-items: center; justify-content: center; box-shadow: 0 3px 0 #0b0d10; }
    .gear svg { width: 24px; height: 24px; }
    .gear[aria-expanded="true"] { background: #ffd84a; color: #3a2a00; }
    .gear:active { transform: translateY(2px); box-shadow: 0 1px 0 #0b0d10; }
    .settings { margin: 0 18px 14px; }
    .settings[hidden] { display: none; }
    .settings .title { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .try { height: 32px; padding: 0 12px; border-radius: 16px; background: #ffe066; color: #3a2a00;
      font-weight: 800; font-size: 12px; letter-spacing: .5px; display: flex; align-items: center; gap: 6px; flex: none; }
    .try svg { width: 16px; height: 16px; }
    .setting-name { font-weight: 700; font-size: 14px; margin: 4px 0 8px; }
    .volume-row { display: grid; grid-template-columns: 40px minmax(0, 1fr) 40px 52px; align-items: center; gap: 8px; }
    .vol-step { width: 40px; height: 40px; border-radius: 12px; background: #2b313a; color: #e9e6df;
      font-size: 22px; font-weight: 800; line-height: 1; padding: 0; box-shadow: 0 3px 0 #0b0d10; }
    .vol-step:active:not(:disabled) { transform: translateY(2px); box-shadow: 0 1px 0 #0b0d10; }
    input.volume { width: 100%; height: 32px; margin: 0; accent-color: #ffd84a; }
    .vol-value { font: 700 16px/1 ui-monospace, Menlo, Consolas, monospace; text-align: right; }
    .settings .sub:empty { display: none; }
    .asleep { margin: 0 18px 14px; padding: 10px 12px; border-radius: 10px; background: #2a2f37; color: #ffd84a;
      font-size: 13px; }
    .asleep[hidden] { display: none; }
    .warn { padding: 18px; color: #ffb020; }
  `;

  const ICON_HORN = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M3 10v4h4l5 4V6L7 10H3zm13.5 2A4.5 4.5 0 0 0 14 8v8a4.5 4.5 0 0 0 2.5-4zM14 3.2v2.1a7 7 0 0 1 0 13.4v2.1a9 9 0 0 0 0-17.6z"/></svg>';
  const ICON_GEAR = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M19.14 12.94c.04-.3.06-.61.06-.94s-.02-.64-.07-.94l2.03-1.58a.49.49 0 0 0 .12-.61l-1.92-3.32a.49.49 0 0 0-.59-.22l-2.39.96a7 7 0 0 0-1.62-.94l-.36-2.54a.48.48 0 0 0-.48-.41h-3.84a.47.47 0 0 0-.47.41l-.36 2.54a7.3 7.3 0 0 0-1.62.94l-2.39-.96a.49.49 0 0 0-.59.22L2.74 8.87a.48.48 0 0 0 .12.61l2.03 1.58c-.05.3-.09.63-.09.94s.02.64.07.94l-2.03 1.58a.49.49 0 0 0-.12.61l1.92 3.32c.12.22.37.29.59.22l2.39-.96c.5.38 1.03.7 1.62.94l.36 2.54c.05.24.24.41.48.41h3.84c.24 0 .44-.17.47-.41l.36-2.54a7 7 0 0 0 1.62-.94l2.39.96c.22.08.47 0 .59-.22l1.92-3.32a.48.48 0 0 0-.12-.61zM12 15.6a3.6 3.6 0 1 1 0-7.2 3.6 3.6 0 0 1 0 7.2z"/></svg>';
  const ICON_STOP = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5h8l3 3v8l-3 3H8l-3-3V8z"/></svg>';

  function dial() {
    // 240° gauge from -100 (left) to +100 (right).
    const ticks = [];
    for (let v = -100; v <= 100; v += 20) {
      const a = (v / 100) * 120 * Math.PI / 180;
      const x1 = 100 + Math.sin(a) * 78, y1 = 100 - Math.cos(a) * 78;
      const x2 = 100 + Math.sin(a) * (v % 50 === 0 ? 64 : 70), y2 = 100 - Math.cos(a) * (v % 50 === 0 ? 64 : 70);
      ticks.push(`<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="#c9ced6" stroke-width="${v % 50 === 0 ? 3 : 1.5}"/>`);
    }
    const arc = (from, to, colour) => {
      const p = (v) => { const a = (v / 100) * 120 * Math.PI / 180; return `${(100 + Math.sin(a) * 84).toFixed(1)} ${(100 - Math.cos(a) * 84).toFixed(1)}`; };
      return `<path d="M${p(from)} A84 84 0 ${Math.abs(to - from) > 150 ? 1 : 0} 1 ${p(to)}" stroke="${colour}" stroke-width="6" fill="none" stroke-linecap="round"/>`;
    };
    return `<svg viewBox="0 0 200 164" role="img" aria-label="Speedometer">
      ${arc(-100, -2, '#ff8a5c')}${arc(2, 100, '#3ddc63')}${ticks.join('')}
      <text x="27" y="160" fill="#ff8a5c" font-size="12" font-weight="700" text-anchor="middle">REV</text>
      <text x="173" y="160" fill="#3ddc63" font-size="12" font-weight="700" text-anchor="middle">FWD</text>
      <g class="needle"><line x1="100" y1="100" x2="100" y2="30" stroke="#ff3030" stroke-width="4" stroke-linecap="round"/></g>
      <circle cx="100" cy="100" r="9" fill="#d9b56a"/>
      <text class="value" x="100" y="130" fill="#e9e6df" font-size="20" font-weight="700" text-anchor="middle">0%</text>
      <text x="100" y="145" fill="#a9b0ba" font-size="9" font-weight="700" letter-spacing="1.5" text-anchor="middle">POWER</text>
    </svg>`;
  }

  class DuploTrainCard extends HTMLElement {
    static getConfigElement() { return document.createElement('duplo-train-card-editor'); }

    static getStubConfig(hass) {
      return { device: trainDevices(hass)[0] || '' };
    }

    setConfig(config) {
      this._config = config || {};
      this._built = false;
      if (this._hass) this._render();
    }

    set hass(hass) {
      this._hass = hass;
      this._render();
    }

    getCardSize() { return 9; }

    getGridOptions() { return { columns: 12, min_columns: 6, rows: 'auto' }; }

    _render() {
      const hass = this._hass;
      if (!hass || !this._config) return;
      if (!this.shadowRoot) this.attachShadow({ mode: 'open' });
      const deviceId = this._config.device;
      const ents = deviceId ? findEntities(hass, deviceId) : {};
      if (!deviceId || !ents.speed) {
        this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card><div class="roof"></div>
          <div class="warn">${deviceId ? 'This device has no DUPLO train entities.' : 'Choose a DUPLO train in the card settings.'}</div></ha-card>`;
        this._built = false;
        return;
      }
      if (!this._built || this._deviceId !== deviceId) this._build(ents, deviceId);
      this._update(ents);
    }

    _build(ents, deviceId) {
      this._deviceId = deviceId;
      const colours = Object.entries(LIGHTS).map(([name, c]) =>
        `<button class="colour ${name === 'off' ? 'off' : ''}" style="--c:${c}" data-colour="${name}"
          aria-label="Headlight ${name.replace('_', ' ')}" title="${name.replace('_', ' ')}"></button>`).join('');
      this.shadowRoot.innerHTML = `<style>${STYLE}</style>
        <ha-card>
          <div class="roof"></div>
          <div class="head">
            <div class="plate"></div>
            <div class="lamps">
              <div class="lamp"><span class="led conn"></span>Link</div>
              <div class="lamp"><span class="led batt"></span>Battery</div>
            </div>
            <button class="gear" aria-label="Settings" aria-expanded="false" title="Settings">${ICON_GEAR}</button>
          </div>
          <div class="settings panel" hidden>
            <div class="title"><span>SETTINGS</span>
              <button class="try" aria-label="Play the horn to hear the volume">${ICON_HORN}TRY</button></div>
            <div class="setting-name">Volume</div>
            <div class="volume-row">
              <button class="vol-step vol-down" aria-label="Quieter">−</button>
              <input class="volume" type="range" min="0" max="100" step="5" value="50" aria-label="Volume">
              <button class="vol-step vol-up" aria-label="Louder">+</button>
              <span class="vol-value">–</span>
            </div>
            <div class="sub settings-note"></div>
          </div>
          <div class="asleep" hidden>Asleep or out of range. Press the button on top of the train to wake it.</div>
          <div class="console">
            <div class="left">
              <div class="dial">${dial()}<div class="readout"></div></div>
              <button class="big horn">${ICON_HORN}HORN</button>
              <button class="big stop">${ICON_STOP}STOP</button>
            </div>
            <div class="throttle">
              <button class="step up" aria-label="Faster forward">▲<small>+5</small></button>
              <div class="slot"><input class="lever" type="range" min="-100" max="100" step="5" value="0"
                aria-label="Throttle"></div>
              <button class="step down" aria-label="Slower or reverse">▼<small>−5</small></button>
            </div>
          </div>
          <div class="section"><div class="title">HEADLIGHTS</div><div class="colours-wrap"><div class="colours">${colours}</div></div></div>
          <div class="info">
            <div class="panel tiles-panel">
              <div class="title">TILES</div>
              <div class="tiles">
                <div class="history">${'<div class="pill empty"></div>'.repeat(4)}</div>
                <div class="pill latest"></div>
              </div>
              <div class="latest-info"><span class="tile-name">–</span> <span class="sub tile-when"></span></div>
            </div>
            <div class="panel">
              <div class="title">BATTERY</div>
              <div class="battery"><div class="big-number pct">–</div><div class="cell"><div class="charge"></div></div></div>
              <div class="sub volts"></div>
            </div>
          </div>
          <div class="foot"><span>Home Assistant control</span>
            <button class="switch" role="switch" aria-label="Home Assistant control"></button></div>
        </ha-card>`;
      const $ = (s) => this.shadowRoot.querySelector(s);
      this._el = {
        plate: $('.plate'), conn: $('.led.conn'), batt: $('.led.batt'), asleep: $('.asleep'),
        needle: $('.needle'), value: $('.dial .value'), readout: $('.readout'), lever: $('.lever'),
        stop: $('.stop'), horn: $('.horn'), colours: [...this.shadowRoot.querySelectorAll('.colour')],
        charge: $('.charge'), pct: $('.pct'), volts: $('.volts'), pill: $('.pill.latest'),
        history: [...this.shadowRoot.querySelectorAll('.history .pill')], up: $('.step.up'), down: $('.step.down'),
        tileName: $('.tile-name'), tileWhen: $('.tile-when'), sw: $('.switch'),
        gear: $('.gear'), settings: $('.settings'), volume: $('.volume'), volValue: $('.vol-value'),
        volDown: $('.vol-down'), volUp: $('.vol-up'), tryHorn: $('.try'), note: $('.settings-note'),
      };
      const call = (domain, service, data) => this._hass.callService(domain, service, data);
      const e = () => findEntities(this._hass, this._deviceId);
      const lever = this._el.lever;
      // Sends the speed while the lever moves: at once, then at most every SEND_MS,
      // always ending with the latest value.
      this._pending = null;
      this._timer = null;
      const send = (v) => {
        this._holdUntil = Date.now() + HOLD_MS;
        this._pending = v;
        if (this._timer) return;
        const fire = () => {
          if (this._pending === null) { this._timer = null; return; }
          const value = this._pending;
          this._pending = null;
          call('number', 'set_value', { entity_id: e().speed, value });
          this._timer = setTimeout(fire, SEND_MS);
        };
        fire();
      };
      const setLever = (v) => {
        v = Math.max(-100, Math.min(100, Math.round(v / STEP) * STEP));
        lever.value = String(v);
        this._showSpeed(v);
        send(v);
      };
      lever.addEventListener('pointerdown', () => { this._dragging = true; });
      for (const end of ['pointerup', 'pointercancel']) lever.addEventListener(end, () => { this._dragging = false; });
      lever.addEventListener('input', () => setLever(Number(lever.value)));
      lever.addEventListener('change', () => { this._dragging = false; setLever(Number(lever.value)); });
      this._el.up.addEventListener('click', () => setLever(Number(lever.value) + STEP));
      this._el.down.addEventListener('click', () => setLever(Number(lever.value) - STEP));
      this._el.stop.addEventListener('click', () => {
        this._pending = null;
        this._holdUntil = Date.now() + HOLD_MS;
        lever.value = 0;
        this._showSpeed(0);
        call('button', 'press', { entity_id: e().stop });
      });
      this._el.horn.addEventListener('click', () => call('button', 'press', { entity_id: e().horn }));
      for (const b of this._el.colours) {
        b.addEventListener('click', () => call('select', 'select_option', { entity_id: e().light, option: b.dataset.colour }));
      }
      this._el.sw.addEventListener('click', () => call('switch', 'toggle', { entity_id: e().control }));
      this._el.gear.addEventListener('click', () => {
        const open = this._el.settings.hidden;
        this._el.settings.hidden = !open;
        this._el.gear.setAttribute('aria-expanded', String(open));
      });
      // Volume: sent when the slider is let go or a step button is pressed.
      const vol = this._el.volume;
      const setVolume = (v) => {
        v = Math.max(0, Math.min(100, Math.round(v / STEP) * STEP));
        vol.value = String(v);
        this._el.volValue.textContent = `${v}%`;
        this._volHoldUntil = Date.now() + HOLD_MS;
        call('number', 'set_value', { entity_id: e().volume, value: v });
      };
      vol.addEventListener('pointerdown', () => { this._volDragging = true; });
      for (const end of ['pointerup', 'pointercancel']) vol.addEventListener(end, () => { this._volDragging = false; });
      vol.addEventListener('input', () => { this._el.volValue.textContent = `${vol.value}%`; });
      vol.addEventListener('change', () => { this._volDragging = false; setVolume(Number(vol.value)); });
      this._el.volDown.addEventListener('click', () => setVolume(Number(vol.value) - STEP));
      this._el.volUp.addEventListener('click', () => setVolume(Number(vol.value) + STEP));
      this._el.tryHorn.addEventListener('click', () => call('button', 'press', { entity_id: e().horn }));
      this._built = true;
      this._tileLog = new Map();
      this._loadTileHistory(ents.tile);
    }

    // The tile event entity's history gives the earlier tiles; live events are added in _update.
    async _loadTileHistory(entityId) {
      if (!entityId || !this._hass.callWS) return;
      try {
        const result = await this._hass.callWS({
          type: 'history/history_during_period', entity_ids: [entityId],
          start_time: new Date(Date.now() - HISTORY_DAYS * 86400000).toISOString(),
          minimal_response: false, no_attributes: false, significant_changes_only: false,
        });
        for (const row of result?.[entityId] || []) this._logTile(row.a?.event_type, row.s);
        this._renderTiles();
      } catch (err) {
        // History is optional: without it the card shows tiles from now on.
      }
    }

    _logTile(type, when) {
      const at = Date.parse(when);
      if (type && Number.isFinite(at)) this._tileLog.set(at, type);
    }

    _renderTiles() {
      const el = this._el;
      const recent = [...this._tileLog.entries()].sort((a, b) => a[0] - b[0]).slice(-5);
      const latest = recent.pop();
      const icon = (type) => {
        const [, , ink, path] = TILES[type] || TILES.unknown;
        return `<svg viewBox="0 0 24 24" stroke="${ink}"><path d="${path}"/></svg>`;
      };
      const older = Array(4 - recent.length).fill(null).concat(recent);
      older.forEach((item, i) => {
        const pill = el.history[i];
        pill.className = `pill${item ? '' : ' empty'}`;
        pill.style.background = item ? (TILES[item[1]] || TILES.unknown)[1] : '';
        pill.innerHTML = item ? icon(item[1]) : '';
        pill.title = item ? `${(TILES[item[1]] || TILES.unknown)[0]} · ${ago(item[0])}` : '';
      });
      if (!latest) {
        el.tileName.textContent = 'None yet';
        el.pill.style.background = '#2b313a';
        el.pill.innerHTML = '';
        el.tileWhen.textContent = '';
        return;
      }
      el.tileName.textContent = (TILES[latest[1]] || TILES.unknown)[0];
      el.pill.style.background = (TILES[latest[1]] || TILES.unknown)[1];
      el.pill.innerHTML = icon(latest[1]);
      el.tileWhen.textContent = ago(latest[0]);
    }

    _showSpeed(v) {
      const angle = Math.max(-100, Math.min(100, v)) / 100 * 120;
      this._el.needle.setAttribute('transform', `rotate(${angle} 100 100)`);
      this._el.value.textContent = `${v > 0 ? '+' : ''}${Math.round(v)}%`;
    }

    _update(ents) {
      const hass = this._hass, el = this._el;
      const device = hass.devices?.[this._deviceId];
      el.plate.textContent = device?.name_by_user || device?.name || 'DUPLO Train';
      const connected = hass.states[ents.connected]?.state === 'on';
      el.conn.className = `led conn ${connected ? 'on green' : 'on red'}`;
      const low = hass.states[ents.batteryLow]?.state === 'on';
      const level = num(hass, ents.battery);
      // Same bands as the battery bar: green above 40 %, orange to 21 %, red (blinking) at 20 % or a low-voltage alert.
      const battColour = low || (level !== null && level <= 20) ? 'on red blink'
        : level !== null && level <= 40 ? 'on amber' : level !== null || connected ? 'on green' : '';
      el.batt.className = `led batt ${battColour}`;
      el.asleep.hidden = connected;

      const motor = num(hass, ents.motor);
      const speed = motor ?? num(hass, ents.speed) ?? 0;
      const measured = num(hass, ents.measured);
      if (!this._dragging && !(Date.now() < (this._holdUntil || 0))) {
        el.lever.value = String(Math.round(speed / STEP) * STEP);
        this._showSpeed(speed);
      }
      // POWER: what the motor is given. SPEED: what the wheels actually do (the train's speedometer).
      const signed = (v) => (v === null ? '–' : `${v > 0 ? '+' : ''}${Math.round(v)}%`);
      el.readout.innerHTML = connected
        ? `<span title="How fast the wheels actually turn">SPEED ${signed(measured)}</span>`
        : '<span>OFFLINE</span>';

      const enabled = hass.states[ents.control]?.state === 'on';
      for (const b of [el.lever, el.up, el.down, el.stop, el.horn, ...el.colours]) b.disabled = !connected;
      const light = hass.states[ents.light]?.state;
      for (const b of el.colours) b.classList.toggle('selected', b.dataset.colour === light);
      el.sw.classList.toggle('on', enabled);

      const volume = num(hass, ents.volume);
      for (const b of [el.volume, el.volDown, el.volUp, el.tryHorn]) b.disabled = !connected || !ents.volume;
      if (!this._volDragging && !(Date.now() < (this._volHoldUntil || 0))) {
        if (volume !== null) el.volume.value = String(volume);
        el.volValue.textContent = volume === null ? '–' : `${Math.round(volume)}%`;
      }
      el.note.textContent = !ents.volume ? 'Update the DUPLO Train integration to change the volume.'
        : connected ? '' : 'Wake the train to change its settings.';
      el.sw.setAttribute('aria-checked', String(enabled));

      const pct = num(hass, ents.battery);
      el.pct.textContent = pct === null ? '–' : `${Math.round(pct)}%`;
      el.charge.style.width = `${pct ?? 0}%`;
      el.charge.style.background = pct !== null && (pct <= 20 || low) ? '#ff3b30' : pct !== null && pct <= 40 ? '#ffb020' : '#3ddc63';
      const volts = num(hass, ents.voltage);
      const voltsUnit = hass.states[ents.voltage]?.attributes?.unit_of_measurement;
      el.volts.textContent = volts === null ? (low ? 'Low battery' : '') :
        `${(voltsUnit === 'mV' ? volts / 1000 : volts).toFixed(2)} V${low ? ' · low' : ''}`;

      const fired = hass.states[ents.tile];
      this._logTile(fired?.attributes?.event_type || hass.states[ents.lastTile]?.state, fired?.state);
      this._renderTiles();
    }
  }

  function ago(ms) {
    const s = Math.max(0, Math.round((Date.now() - ms) / 1000));
    if (s < 60) return `${s}s ago`;
    if (s < 3600) return `${Math.round(s / 60)} min ago`;
    if (s < 86400) return `${Math.round(s / 3600)} h ago`;
    return `${Math.round(s / 86400)} d ago`;
  }

  class DuploTrainCardEditor extends HTMLElement {
    setConfig(config) { this._config = { ...config }; this._render(); }
    set hass(hass) { this._hass = hass; this._render(); }
    _render() {
      if (!this._hass || !this._config) return;
      if (!this._form) {
        this._form = document.createElement('ha-form');
        this._form.computeLabel = () => 'Train';
        this._form.addEventListener('value-changed', (ev) => {
          this._config = { ...this._config, ...ev.detail.value };
          this.dispatchEvent(new CustomEvent('config-changed', { detail: { config: this._config }, bubbles: true, composed: true }));
        });
        this.appendChild(this._form);
      }
      this._form.hass = this._hass;
      this._form.schema = [{ name: 'device', required: true, selector: { device: { integration: DOMAIN } } }];
      this._form.data = this._config;
    }
  }

  if (!customElements.get('duplo-train-card')) customElements.define('duplo-train-card', DuploTrainCard);
  if (!customElements.get('duplo-train-card-editor')) customElements.define('duplo-train-card-editor', DuploTrainCardEditor);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === 'duplo-train-card')) {
    window.customCards.push({ type: 'duplo-train-card', name: 'DUPLO train cab',
      description: 'Drive one LEGO DUPLO train: throttle, stop, horn, headlights, battery and tiles.', preview: true });
  }
})();
