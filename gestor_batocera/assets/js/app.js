(() => {
  const SECCIONES = {
    ports: { titulo: 'PORTS', carpeta: 'ports', api: 'info_ports.php', ayuda: 'Ports para el instalador de Batocera. Sube el .rar por FTP a descargas/ports y escribe aquí su nombre.' },
    scripts: { titulo: 'SCRIPTS', carpeta: 'scripts', api: 'info_scripts.php', ayuda: 'Scripts descargables. Sube el fichero por FTP a descargas/scripts y escribe aquí su nombre.' },
    servicios: { titulo: 'SERVICIOS', carpeta: 'servicios', api: 'info_servicios.php', ayuda: 'Servicios de Batocera. Sube el fichero por FTP a descargas/servicios y escribe aquí su nombre.' },
    tutoriales: { titulo: 'TUTORIALES', carpeta: null, api: 'tutoriales.php', ayuda: 'Vídeos de YouTube que muestra el port de Tutoriales.' },
    avisos: { titulo: 'AVISOS', carpeta: null, api: 'avisos.php', ayuda: 'Vídeos de YouTube con avisos (título y enlace), con la misma lógica que los tutoriales.' },
    toolbox: { titulo: 'RETROAL TOOLBOX', api: 'info_toolbox.php' },
    copias: { titulo: 'COPIAS BD' },
    documentacion: { titulo: 'DOCUMENTACIÓN' },
  };
  // Secciones que son solo título + enlace de YouTube (tablas tutoriales y avisos)
  const esVideo = (s) => s === 'tutoriales' || s === 'avisos';
  const $ = (id) => document.getElementById(id);
  let seccion = 'ports';
  let items = [];

  async function api(url, datos) {
    const res = await fetch(url, datos ? {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(datos),
      credentials: 'same-origin',
    } : { credentials: 'same-origin' });
    const json = await res.json();
    if (json && json.error) {
      if (json.status === 401 && url.includes('admin.php')) mostrar(false);
      throw new Error(json.error);
    }
    return json;
  }

  function aviso(texto, mal) {
    const a = $('aviso');
    a.textContent = texto;
    a.classList.toggle('mal', !!mal);
    a.hidden = false;
    clearTimeout(aviso.t);
    aviso.t = setTimeout(() => { a.hidden = true; }, 3500);
  }

  function esc(s) {
    const d = document.createElement('div');
    d.textContent = s ?? '';
    return d.innerHTML;
  }

  function mostrar(logueado, usuario) {
    $('login').hidden = logueado;
    $('app').hidden = !logueado;
    if (logueado) {
      $('nombre-usuario').textContent = usuario || '';
      cargar();
    } else {
      $('clave').value = '';
    }
  }

  async function cargar() {
    const cfg = SECCIONES[seccion];
    document.querySelectorAll('.tab').forEach((t) => {
      const activa = t.dataset.seccion === seccion;
      t.classList.toggle('activa', activa);
      t.setAttribute('aria-selected', activa);
    });
    $('tabs-select').value = seccion;
    $('panel-toolbox').hidden = seccion !== 'toolbox';
    $('panel-copias').hidden = seccion !== 'copias';
    $('panel-documentacion').hidden = seccion !== 'documentacion';
    $('panel-lista').hidden = ['toolbox', 'copias', 'documentacion'].includes(seccion);
    if (seccion === 'toolbox') return cargarToolbox();
    if (seccion === 'copias') return cargarCopias();
    if (seccion === 'documentacion') return cargarDocumentacion();
    $('titulo-seccion').textContent = cfg.titulo;
    $('ayuda').textContent = cfg.ayuda;
    $('btn-json').href = 'api/' + cfg.api;
    try {
      const r = await api('api/admin.php?seccion=' + seccion);
      items = r.items;
      $('lista-archivos').innerHTML = (r.archivos || []).map((a) => `<option value="${esc(a)}">`).join('');
      pintar();
    } catch (e) {
      aviso(e.message, true);
    }
  }

  async function cargarToolbox() {
    $('tb-error').textContent = '';
    try {
      const r = await api('api/admin.php?seccion=toolbox');
      $('tb-version').value = r.version;
      $('tb-activo').checked = r.activo;
      $('tb-fichero').innerHTML = r.existe
        ? `FICHERO: ${esc(r.fichero)} <span class="si">[OK]</span> <a class="boton chico" href="api/admin.php?seccion=toolbox&descargar=1">DESCARGAR RAR</a>`
        : 'FICHERO: retroal_toolbox.rar <span class="no">[NO EXISTE EN descargas/ - no se publica]</span>';
    } catch (e) {
      aviso(e.message, true);
    }
  }

  // Copias de la base de datos: el nombre es gestor_AAAA-MM-DD_HH-MM-SS.sqlite
  function fechaCopia(f) {
    const m = f.match(/^gestor_(\d{4})-(\d{2})-(\d{2})_(\d{2})-(\d{2})-(\d{2})\.sqlite$/);
    return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}:${m[6]}` : f;
  }

  function tamanoCopia(b) {
    return b >= 1048576 ? (b / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(b / 1024)) + ' KB';
  }

  async function cargarCopias() {
    try {
      const r = await api('api/admin.php?seccion=copias');
      $('lista-copias').innerHTML = r.items.length ? r.items.map((c) => `
        <article class="item">
          <div>
            <h3>${esc(fechaCopia(c.fichero))}</h3>
            <p class="meta">${esc(c.fichero)} · ${tamanoCopia(c.tamano)}</p>
          </div>
          <div class="acciones-item">
            <a class="boton chico" href="api/admin.php?seccion=copias&descargar=${encodeURIComponent(c.fichero)}">DESCARGAR</a>
            <button class="boton chico rojo" data-borrar-copia="${esc(c.fichero)}">BORRAR</button>
          </div>
        </article>`).join('') : '<p class="vacio">NO HAY COPIAS - PULSA + NUEVA COPIA</p>';
    } catch (e) {
      aviso(e.message, true);
    }
  }

  // Documentación en PDF (descargas/documentacion)
  let docs = [];

  async function cargarDocumentacion() {
    try {
      const r = await api('api/admin.php?seccion=documentacion');
      docs = r.items;
      $('lista-documentacion').innerHTML = docs.length ? docs.map((d) => {
        const f = new Date(d.fecha * 1000).toLocaleString('es-ES');
        return `
        <article class="item${d.activo ? '' : ' inactivo'}">
          <div>
            <h3>${esc(d.titulo)}</h3>
            <p class="meta">FICHERO: ${esc(d.fichero)} · ${tamanoCopia(d.tamano)} · ${esc(f)}</p>
            <p class="meta">ORDEN: ${d.orden}</p>
          </div>
          <div class="acciones-item">
            <label class="check-activo"><input type="checkbox" data-activo-doc="${d.id}" ${d.activo ? 'checked' : ''}> ACTIVO</label>
            <a class="boton chico" href="api/admin.php?seccion=documentacion&descargar=${d.id}">DESCARGAR</a>
            <button class="boton chico" data-editar-doc="${d.id}">EDITAR</button>
            <button class="boton chico rojo" data-borrar-doc="${d.id}">BORRAR</button>
          </div>
        </article>`;
      }).join('') : '<p class="vacio">NO HAY DOCUMENTOS - PULSA + SUBIR PDF</p>';
    } catch (e) {
      aviso(e.message, true);
    }
  }

  function abrirFormDoc(d) {
    $('doc-modal-titulo').textContent = d ? 'EDITAR DOCUMENTO' : 'SUBIR DOCUMENTO';
    $('d-id').value = d ? d.id : '';
    $('d-titulo').value = d ? d.titulo : '';
    $('d-pdf').value = '';
    $('d-pdf-label').hidden = !!d;
    $('d-orden').value = d ? d.orden : docs.reduce((m, x) => Math.max(m, x.orden), 0) + 1;
    $('d-activo').checked = d ? !!d.activo : true;
    $('d-activo').closest('label').hidden = !!d;
    $('doc-error').textContent = '';
    $('modal-doc').hidden = false;
    $('d-titulo').focus();
  }

  $('btn-subir-pdf').addEventListener('click', () => abrirFormDoc(null));
  $('d-cancelar').addEventListener('click', () => { $('modal-doc').hidden = true; });
  $('modal-doc').addEventListener('mousedown', (e) => { if (e.target === $('modal-doc')) $('modal-doc').hidden = true; });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') $('modal-doc').hidden = true; });

  // Al elegir el PDF se propone su nombre como título si aún está vacío
  $('d-pdf').addEventListener('change', (e) => {
    const f = e.target.files[0];
    if (f && !$('d-titulo').value.trim()) $('d-titulo').value = f.name.replace(/\.pdf$/i, '');
  });

  $('form-doc').addEventListener('submit', async (e) => {
    e.preventDefault();
    $('doc-error').textContent = '';
    const id = $('d-id').value;
    $('d-guardar').disabled = true;
    try {
      if (id) {
        await api('api/admin.php', { seccion: 'documentacion', accion: 'guardar', id: +id, titulo: $('d-titulo').value, orden: +$('d-orden').value || 0 });
      } else {
        const file = $('d-pdf').files[0];
        if (!file) throw new Error('Selecciona un PDF');
        const fd = new FormData();
        fd.append('pdf', file);
        fd.append('titulo', $('d-titulo').value);
        fd.append('orden', $('d-orden').value || '0');
        if ($('d-activo').checked) fd.append('activo', '1');
        const res = await fetch('api/admin.php?seccion=documentacion&accion=subir', { method: 'POST', body: fd, credentials: 'same-origin' });
        const json = await res.json().catch(() => ({ error: 'Respuesta no válida del servidor (¿PDF demasiado grande?)' }));
        if (json.error) {
          if (json.status === 401) mostrar(false);
          throw new Error(json.error);
        }
      }
      $('modal-doc').hidden = true;
      aviso(id ? '✔ GUARDADO' : '✔ PDF SUBIDO');
      cargarDocumentacion();
    } catch (err) {
      $('doc-error').textContent = err.message;
    } finally {
      $('d-guardar').disabled = false;
    }
  });

  $('lista-documentacion').addEventListener('change', async (e) => {
    const ch = e.target.closest('[data-activo-doc]');
    if (!ch) return;
    try {
      await api('api/admin.php', { seccion: 'documentacion', accion: 'activar', id: +ch.dataset.activoDoc, activo: ch.checked });
      cargarDocumentacion();
    } catch (err) {
      aviso(err.message, true);
      cargarDocumentacion();
    }
  });

  $('lista-documentacion').addEventListener('click', async (e) => {
    const ed = e.target.closest('[data-editar-doc]');
    if (ed) return abrirFormDoc(docs.find((d) => d.id === +ed.dataset.editarDoc));
    const bo = e.target.closest('[data-borrar-doc]');
    if (!bo) return;
    const d = docs.find((x) => x.id === +bo.dataset.borrarDoc);
    if (!d || !confirm(`¿Borrar "${d.titulo}" y su PDF (${d.fichero})?`)) return;
    try {
      await api('api/admin.php', { seccion: 'documentacion', accion: 'borrar', id: d.id });
      aviso('✔ DOCUMENTO ELIMINADO');
      cargarDocumentacion();
    } catch (err) {
      aviso(err.message, true);
    }
  });

  $('btn-copia').addEventListener('click', async () => {
    try {
      await api('api/admin.php', { seccion: 'copias', accion: 'crear' });
      aviso('✔ COPIA CREADA');
      cargarCopias();
    } catch (err) {
      aviso(err.message, true);
    }
  });

  $('lista-copias').addEventListener('click', async (e) => {
    const bo = e.target.closest('[data-borrar-copia]');
    if (!bo) return;
    const f = bo.dataset.borrarCopia;
    if (!confirm(`¿Borrar la copia del ${fechaCopia(f)}?`)) return;
    try {
      await api('api/admin.php', { seccion: 'copias', accion: 'borrar', fichero: f });
      aviso('✔ COPIA ELIMINADA');
      cargarCopias();
    } catch (err) {
      aviso(err.message, true);
    }
  });

  $('tb-activo').addEventListener('change', async (e) => {
    try {
      await api('api/admin.php', { seccion: 'toolbox', accion: 'activar', activo: e.target.checked });
      aviso(e.target.checked ? '✔ ACTIVADO (visible en la API)' : '✔ DESACTIVADO (oculto en la API)');
    } catch (err) {
      e.target.checked = !e.target.checked;
      aviso(err.message, true);
    }
  });

  $('form-toolbox').addEventListener('submit', async (e) => {
    e.preventDefault();
    $('tb-error').textContent = '';
    try {
      await api('api/admin.php', { seccion: 'toolbox', accion: 'guardar', version: $('tb-version').value });
      aviso('✔ GUARDADO CORRECTAMENTE');
      cargarToolbox();
    } catch (err) {
      $('tb-error').textContent = err.message;
    }
  });

  let selId = null;

  function detalleHtml(it) {
    return `
      <article class="item${it.activo ? '' : ' inactivo'}">
        <div>
          <h3>${esc(it.titulo)}${it.version ? ` <span class="version">${esc(it.version)}</span>` : ''}</h3>
          <div class="resumen-html">${it.resumen_vista ?? esc(it.resumen)}</div>
          <p class="meta">FICHERO: ${esc(it.fichero)}
            ${it.existe ? '<span class="si">[OK]</span>' : '<span class="no">[NO EXISTE EN descargas/' + seccion + ' - no se publica]</span>'}</p>
          <p class="meta">BATOCERA: ${it.bat_desde || it.bat_hasta ? `${it.bat_desde ? 'desde ' + esc(it.bat_desde) : ''} ${it.bat_hasta ? 'hasta ' + esc(it.bat_hasta) : ''}` : 'todas las versiones'}</p>
          <p class="meta">ORDEN: ${it.orden}</p>
        </div>
        <div class="acciones-item">
          <label class="check-activo"><input type="checkbox" data-activo="${it.id}" ${it.activo ? 'checked' : ''}> ACTIVO</label>
          ${it.existe ? `<a class="boton chico" href="api/admin.php?seccion=${seccion}&descargar=${it.id}">DESCARGAR</a>` : ''}
          <button class="boton chico" data-editar="${it.id}">EDITAR</button>
          <button class="boton chico rojo" data-borrar="${it.id}">BORRAR</button>
        </div>
      </article>`;
  }

  const POR_PAGINA = 10;
  let pagina = 1;
  let filtro = '';
  let estado = 'todos';

  const normalizar = (s) => (s ?? '').toString().normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

  function asegurarBuscador() {
    let b = $('buscador');
    if (!b) {
      b = document.createElement('input');
      b.id = 'buscador';
      b.type = 'search';
      b.autocomplete = 'off';
      b.style.cssText = 'width:100%;box-sizing:border-box;margin:0 0 14px';
      $('lista').before(b);
      b.addEventListener('input', () => {
        filtro = b.value;
        pagina = 1;
        pintar();
      });
    }
    b.placeholder = 'BUSCAR POR TÍTULO...';
    b.hidden = false;
    return b;
  }

  function pintarPaginador(totalPag) {
    let p = $('paginador');
    if (!p) {
      p = document.createElement('div');
      p.id = 'paginador';
      p.style.cssText = 'display:flex;gap:12px;align-items:center;justify-content:center;margin:14px 0';
      $('lista').after(p);
      p.addEventListener('click', (e) => {
        const b = e.target.closest('[data-pag]');
        if (!b) return;
        pagina += Number(b.dataset.pag);
        pintar();
      });
    }
    p.hidden = totalPag <= 1;
    p.innerHTML = `
      <button type="button" class="boton chico" data-pag="-1" ${pagina <= 1 ? 'disabled' : ''}>« ANTERIOR</button>
      <span>PÁGINA ${pagina} / ${totalPag}</span>
      <button type="button" class="boton chico" data-pag="1" ${pagina >= totalPag ? 'disabled' : ''}>SIGUIENTE »</button>`;
  }

  function pintar() {
    const esTut = esVideo(seccion);
    $('lista').classList.toggle('dos-col', esTut);
    $('lista').classList.toggle('maestro', !esTut);
    if ($('paginador')) $('paginador').hidden = true;
    if ($('buscador')) $('buscador').hidden = true;
    if ($('contador')) $('contador').hidden = true;
    if ($('filtro-estado')) $('filtro-estado').hidden = true;
    if (!items.length) {
      $('lista').innerHTML = '<p class="vacio">NO HAY ELEMENTOS - PULSA + NUEVO</p>';
      return;
    }
    if (!esTut) {
      if (!items.some((i) => i.id === selId)) selId = items[0].id;
      const sel = items.find((i) => i.id === selId);
      $('lista').innerHTML = `
        <nav class="lista-nombres">${items.map((it) => `
          <button type="button" class="nombre-item${it.id === selId ? ' sel' : ''}${it.activo ? '' : ' inactivo'}" data-sel="${it.id}">${esc(it.titulo)}</button>`).join('')}
        </nav>
        <div class="detalle-item">${detalleHtml(sel)}</div>`;
      return;
    }
    asegurarBuscador();
    const activos = items.filter((i) => i.activo).length;
    let c = $('contador');
    if (!c) {
      c = document.createElement('p');
      c.id = 'contador';
      c.className = 'meta';
      c.style.margin = '0 0 12px';
      $('buscador').after(c);
      const r = document.createElement('div');
      r.id = 'filtro-estado';
      r.style.cssText = 'display:flex;gap:18px;margin:0 0 12px';
      r.innerHTML = ['todos', 'activos', 'inactivos'].map((v) => `
        <label><input type="radio" name="estado" value="${v}"> ${v.toUpperCase()}</label>`).join('');
      c.after(r);
      r.addEventListener('change', (e) => {
        estado = e.target.value;
        pagina = 1;
        pintar();
      });
    }
    $('filtro-estado').hidden = false;
    $('filtro-estado').querySelector(`input[value="${estado}"]`).checked = true;
    c.hidden = false;
    c.textContent = `TOTAL: ${items.length} · ACTIVOS: ${activos} · INACTIVOS: ${items.length - activos}`;
    const coincidentes = items.filter((i) => normalizar(i.titulo).includes(normalizar(filtro.trim()))
      && (estado === 'todos' || (estado === 'activos') === !!i.activo));
    if (!coincidentes.length) {
      $('lista').innerHTML = '<p class="vacio">NINGÚN RESULTADO</p>';
      return;
    }
    const totalPag = Math.ceil(coincidentes.length / POR_PAGINA);
    pagina = Math.min(Math.max(pagina, 1), totalPag);
    const visibles = coincidentes.slice((pagina - 1) * POR_PAGINA, pagina * POR_PAGINA);
    pintarPaginador(totalPag);
    $('lista').innerHTML = visibles.map((it) => `
      <article class="item${it.activo ? '' : ' inactivo'}">
        <div>
          <h3>${esc(it.titulo)}${!esTut && it.version ? ` <span class="version">${esc(it.version)}</span>` : ""}</h3>
          ${esTut ? `<p class="meta">${/^https?:\/\//i.test(it.enlace || '') ? `<a href="${esc(it.enlace)}" target="_blank" rel="noopener noreferrer">${esc(it.enlace)}</a>` : esc(it.enlace)}</p>` : `
            <div class="resumen-html">${it.resumen_vista ?? esc(it.resumen)}</div>
            <p class="meta">FICHERO: ${esc(it.fichero)}
              ${it.existe ? '<span class="si">[OK]</span>' : '<span class="no">[NO EXISTE EN descargas/' + seccion + ' - no se publica]</span>'}</p>`}
          ${esTut && seccion !== 'avisos' ? '' : `<p class="meta">BATOCERA: ${it.bat_desde || it.bat_hasta ? `${it.bat_desde ? 'desde ' + esc(it.bat_desde) : ''} ${it.bat_hasta ? 'hasta ' + esc(it.bat_hasta) : ''}` : 'todas las versiones'}</p>`}
          <p class="meta">ORDEN: ${it.orden}${seccion === 'avisos' && it.fecha_aviso ? ` · FECHA: ${esc(it.fecha_aviso.split('-').reverse().join('/'))}${it.dias_vigencia ? ` (${it.dias_vigencia} días)` : ''}` : ''}</p>
        </div>
        <div class="acciones-item">
          <label class="check-activo"><input type="checkbox" data-activo="${it.id}" ${it.activo ? 'checked' : ''}> ACTIVO</label>
          ${it.existe ? `<a class="boton chico" href="api/admin.php?seccion=${seccion}&descargar=${it.id}">DESCARGAR</a>` : ''}
          <button class="boton chico" data-editar="${it.id}">EDITAR</button>
          <button class="boton chico rojo" data-borrar="${it.id}">BORRAR</button>
        </div>
      </article>`).join('');
  }

  function abrirForm(it) {
    const esTut = esVideo(seccion);
    $('modal-titulo').textContent = (it ? 'EDITAR ' : 'NUEVO ') + SECCIONES[seccion].titulo.replace(/S$/, '');
    $('f-id').value = it ? it.id : '';
    $('f-titulo').value = it ? it.titulo : '';
    cargarResumen(it ? (it.resumen_vista ?? '') : '');
    $('f-fichero').value = it ? (it.fichero || '') : '';
    $('f-version').value = it ? (it.version || '') : 'V1';
    $('f-desde').value = it ? (it.bat_desde || '') : '';
    $('f-hasta').value = it ? (it.bat_hasta || '') : '';
    $('f-enlace').value = it ? (it.enlace || '') : '';
    $('f-orden').value = it ? it.orden : (items.reduce((m, x) => Math.max(m, x.orden), 0) + 1);
    $('carpeta').textContent = SECCIONES[seccion].carpeta || '';
    document.querySelectorAll('.solo-elementos').forEach((e) => { e.hidden = esTut; });
    document.querySelectorAll('.solo-tutoriales').forEach((e) => { e.hidden = !esTut; });
    document.querySelectorAll('.solo-versiones').forEach((e) => { e.hidden = esTut && seccion !== 'avisos'; });
    $('f-fichero').required = !esTut;
    $('f-fecha-aviso').value = it ? (it.fecha_aviso || '') : '';
    $('f-dias').value = it && it.dias_vigencia ? it.dias_vigencia : '';
    document.querySelectorAll('.solo-avisos').forEach((e) => { e.hidden = seccion !== 'avisos'; });
    $('f-enlace').required = esTut;
    $('form-error').textContent = '';
    $('modal').hidden = false;
    $('f-titulo').focus();
  }

  // Editor visual (Quill) del resumen; el servidor vuelve a limpiar el HTML al guardar
  const COLORES = ['#ffe600', '#00f0ff', '#ff2bd6', '#39ff14', '#ff8a00', '#ff3b3b', '#ffffff', '#9aa0a6'];
  const quill = new Quill('#editor-resumen', {
    theme: 'snow',
    placeholder: 'Descripción...',
    formats: ['header', 'bold', 'italic', 'underline', 'strike', 'color', 'list'],
    modules: {
      toolbar: [
        [{ header: [2, 3, false] }],
        ['bold', 'italic', 'underline', 'strike'],
        [{ color: COLORES }],
        [{ list: 'ordered' }, { list: 'bullet' }],
        ['clean'],
      ],
    },
  });

  function cargarResumen(html) {
    quill.setContents([]);
    if (html) quill.clipboard.dangerouslyPasteHTML(html);
    quill.history.clear();
  }

  function resumenHtml() {
    return quill.getText().trim() === '' ? '' : quill.root.innerHTML;
  }

  $('form-login').addEventListener('submit', async (e) => {
    e.preventDefault();
    $('login-error').textContent = '';
    try {
      const r = await api('api/auth.php', { accion: 'login', usuario: $('usuario').value, clave: $('clave').value });
      mostrar(true, r.usuario);
    } catch (err) {
      $('login-error').textContent = 'GAME OVER: ' + err.message;
    }
  });

  $('btn-salir').addEventListener('click', async () => {
    await api('api/auth.php', { accion: 'logout' });
    mostrar(false);
  });

  function cambiarSeccion(nueva) {
    seccion = nueva;
    pagina = 1;
    filtro = '';
    estado = 'todos';
    if ($('buscador')) $('buscador').value = '';
    cargar();
  }

  $('tabs').addEventListener('click', (e) => {
    const t = e.target.closest('.tab');
    if (t) cambiarSeccion(t.dataset.seccion);
  });
  $('tabs-select').addEventListener('change', (e) => cambiarSeccion(e.target.value));

  $('btn-nuevo').addEventListener('click', () => abrirForm(null));
  $('btn-cancelar').addEventListener('click', () => { $('modal').hidden = true; });
  $('modal').addEventListener('mousedown', (e) => { if (e.target === $('modal')) $('modal').hidden = true; });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') { $('modal').hidden = true; } });

  $('lista').addEventListener('change', async (e) => {
    const ch = e.target.closest('[data-activo]');
    if (!ch) return;
    try {
      await api('api/admin.php', { seccion, accion: 'activar', id: Number(ch.dataset.activo), activo: ch.checked });
      aviso(ch.checked ? '✔ ACTIVADO (visible en la API)' : '✔ DESACTIVADO (oculto en la API)');
      cargar();
    } catch (err) {
      ch.checked = !ch.checked;
      aviso(err.message, true);
    }
  });

  $('lista').addEventListener('click', async (e) => {
    const se = e.target.closest('[data-sel]');
    if (se) {
      selId = Number(se.dataset.sel);
      pintar();
      return;
    }
    const ed = e.target.closest('[data-editar]');
    const bo = e.target.closest('[data-borrar]');
    if (ed) {
      abrirForm(items.find((i) => String(i.id) === ed.dataset.editar));
    } else if (bo) {
      const it = items.find((i) => String(i.id) === bo.dataset.borrar);
      if (!confirm(`¿Borrar "${it.titulo}"? (el fichero de descargas no se borra)`)) return;
      try {
        await api('api/admin.php', { seccion, accion: 'borrar', id: it.id });
        aviso('✔ ELIMINADO CORRECTAMENTE');
        cargar();
      } catch (err) {
        aviso(err.message, true);
      }
    }
  });

  $('form-item').addEventListener('submit', async (e) => {
    e.preventDefault();
    const datos = {
      seccion,
      accion: 'guardar',
      id: Number($('f-id').value) || 0,
      titulo: $('f-titulo').value,
      orden: Number($('f-orden').value) || 0,
    };
    if (esVideo(seccion)) {
      datos.enlace = $('f-enlace').value;
      if (seccion === 'avisos') {
        datos.fecha_aviso = $('f-fecha-aviso').value;
        datos.dias_vigencia = $('f-dias').value;
      }
    } else {
      datos.resumen = resumenHtml();
      datos.fichero = $('f-fichero').value;
      datos.version = $('f-version').value;
    }
    if (!esVideo(seccion) || seccion === 'avisos') {
      datos.bat_desde = $('f-desde').value;
      datos.bat_hasta = $('f-hasta').value;
    }
    try {
      await api('api/admin.php', datos);
      $('modal').hidden = true;
      aviso('✔ GUARDADO CORRECTAMENTE');
      cargar();
    } catch (err) {
      $('form-error').textContent = err.message;
    }
  });

  api('api/auth.php', { accion: 'estado' })
    .then((r) => mostrar(r.autenticado, r.usuario))
    .catch(() => mostrar(false));
  // Versión: solo V mayúscula + número
  ['f-version', 'tb-version'].forEach((id) => $(id).addEventListener('input', e => {
    const n = e.target.value.replace(/[^0-9]/g, '');
    e.target.value = e.target.value.trim() === '' ? '' : 'V' + n;
  }));
})();
