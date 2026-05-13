/**
 * MEDSTOCK — api.js
 * Backend: FastAPI corriendo en http://localhost:8000
 * Base de datos: MySQL via phpMyAdmin/XAMPP
 * SIN Django, SIN Node.js
 */

const API_BASE = 'http://localhost:8000/api';

/* ============================================================
   UTILIDADES JWT
============================================================ */
const Auth = {
  getToken()   { return localStorage.getItem('ms_access_token'); },
  setToken(t)  { localStorage.setItem('ms_access_token', t); },
  getUser()    { return JSON.parse(localStorage.getItem('medistock_user') || 'null'); },
  setUser(u)   { localStorage.setItem('medistock_user', JSON.stringify(u)); },

  isLoggedIn() { return !!this.getToken() && !!this.getUser(); },

  logout() {
    localStorage.removeItem('ms_access_token');
    localStorage.removeItem('medistock_user');
    localStorage.removeItem('medistock_cart');
    window.location.href = 'inicio.html';
  },

  headers(extra = {}) {
    const h = { 'Content-Type': 'application/json', ...extra };
    const t = this.getToken();
    if (t) h['Authorization'] = `Bearer ${t}`;
    return h;
  }
};

/* ============================================================
   FETCH BASE
============================================================ */
async function apiFetch(path, options = {}) {
  const url = `${API_BASE}${path}`;
  options.headers = options.headers || Auth.headers();
  try {
    const resp = await fetch(url, options);
    if (resp.status === 401) {
      Auth.logout();
      return null;
    }
    return resp;
  } catch (e) {
    console.error('Error conectando con el servidor:', e);
    return null;
  }
}

/* ============================================================
   AUTH API
============================================================ */
const AuthAPI = {
  async login(email, password) {
    const resp = await apiFetch('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password })
    });
    if (!resp) return { ok: false, data: { errores: { non_field_errors: ['No se pudo conectar con el servidor. ¿Está corriendo el backend?'] } } };
    const data = await resp.json();
    if (resp.ok) {
      Auth.setToken(data.access_token);
      Auth.setUser(data.usuario);
    }
    return { ok: resp.ok, data };
  },

  async registro(payload) {
    const resp = await apiFetch('/auth/registro', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (!resp) return { ok: false, data: { errores: { non_field_errors: ['No se pudo conectar'] } } };
    const data = await resp.json();
    if (resp.ok) {
      Auth.setToken(data.access_token);
      Auth.setUser(data.usuario);
    }
    return { ok: resp.ok, data };
  },

  async me() {
    if (!Auth.isLoggedIn()) return null;
    const resp = await apiFetch('/auth/me');
    if (!resp || !resp.ok) return null;
    const data = await resp.json();
    Auth.setUser(data);
    return data;
  }
};

/* ============================================================
   PRODUCTOS API
============================================================ */
const ProductosAPI = {
  async listar(params = {}) {
    const qs = new URLSearchParams(params).toString();
    const resp = await apiFetch(`/productos${qs ? '?' + qs : ''}`);
    if (!resp || !resp.ok) return { productos: [], total: 0 };
    return resp.json();
  },
  async categorias() {
    const resp = await apiFetch('/productos/categorias');
    if (!resp || !resp.ok) return [];
    return resp.json();
  }
};

/* ============================================================
   CARRITO API
============================================================ */
const CarritoAPI = {
  async ver() {
    if (!Auth.isLoggedIn()) return this._carritoLocal();
    const resp = await apiFetch('/carrito');
    if (!resp || !resp.ok) return this._carritoLocal();
    return resp.json();
  },

  async agregar(productoId, cantidad = 1) {
    if (!Auth.isLoggedIn()) return this._agregarLocal(productoId, cantidad);
    const resp = await apiFetch('/carrito/agregar', {
      method: 'POST',
      body: JSON.stringify({ producto_id: productoId, cantidad })
    });
    if (!resp) return null;
    const data = await resp.json();
    if (!resp.ok) { MedistockUI.toast('⚠️', data.detail || 'Error al agregar'); return null; }
    MedistockUI.updateCartBadge(data.total_items || 0);
    return data;
  },

  async actualizar(itemId, cantidad) {
    if (!Auth.isLoggedIn()) return this._actualizarLocal(itemId, cantidad);
    const resp = await apiFetch(`/carrito/actualizar/${itemId}`, {
      method: 'PUT',
      body: JSON.stringify({ cantidad })
    });
    if (!resp || !resp.ok) return null;
    return resp.json();
  },

  async eliminar(itemId) {
    if (!Auth.isLoggedIn()) return this._eliminarLocal(itemId);
    const resp = await apiFetch(`/carrito/eliminar/${itemId}`, { method: 'DELETE' });
    if (!resp || !resp.ok) return null;
    return resp.json();
  },

  async vaciar() {
    localStorage.removeItem('medistock_cart');
    if (!Auth.isLoggedIn()) return;
    await apiFetch('/carrito/vaciar', { method: 'DELETE' });
  },

  // ── carrito local (sin login) ──
  _getLocal()    { return JSON.parse(localStorage.getItem('medistock_cart') || '[]'); },
  _saveLocal(c)  { localStorage.setItem('medistock_cart', JSON.stringify(c)); },
  _carritoLocal() {
    const items = this._getLocal();
    const neto = items.reduce((s, i) => s + (i.precio || 0) * (i.qty || 1), 0);
    return {
      items: items.map(i => ({ id: i.id, producto_detalle: i, cantidad: i.qty || 1, subtotal: i.precio * (i.qty || 1) })),
      total_items: items.reduce((s, i) => s + (i.qty || 1), 0),
      subtotal_neto: neto, iva: Math.round(neto * 0.19),
      total_con_iva: neto + Math.round(neto * 0.19)
    };
  },
  _agregarLocal(productoId, cantidad) {
    const cart = this._getLocal();
    const idx = cart.findIndex(i => i.id === productoId);
    if (idx > -1) cart[idx].qty = (cart[idx].qty || 1) + cantidad;
    else cart.push({ id: productoId, qty: cantidad });
    this._saveLocal(cart);
    MedistockUI.updateCartBadge(cart.reduce((s, i) => s + i.qty, 0));
    return { carrito: this._carritoLocal() };
  },
  _actualizarLocal(itemId, cantidad) {
    const cart = this._getLocal();
    const idx = cart.findIndex(i => i.id === itemId);
    if (idx > -1) cart[idx].qty = cantidad;
    this._saveLocal(cart);
    return { carrito: this._carritoLocal() };
  },
  _eliminarLocal(itemId) {
    const cart = this._getLocal().filter(i => i.id !== itemId);
    this._saveLocal(cart);
    return { carrito: this._carritoLocal() };
  }
};

/* ============================================================
   ÓRDENES API
============================================================ */
const OrdenesAPI = {
  async crear(datos = {}) {
    const resp = await apiFetch('/ordenes/crear', { method: 'POST', body: JSON.stringify(datos) });
    if (!resp) return null;
    const data = await resp.json();
    if (!resp.ok) { MedistockUI.toast('⚠️', data.detail || 'Error al crear la orden'); return null; }
    return data;
  },
  async misOrdenes() {
    const resp = await apiFetch('/ordenes');
    if (!resp || !resp.ok) return [];
    const data = await resp.json();
    return data.ordenes || [];
  }
};

/* ============================================================
   UI COMPARTIDA
============================================================ */
const MedistockUI = {
  toast(icon, msg, duration = 2800) {
    let c = document.getElementById('toastContainer');
    if (!c) {
      c = document.createElement('div');
      c.id = 'toastContainer';
      c.style.cssText = 'position:fixed;bottom:28px;right:28px;z-index:9999;display:flex;flex-direction:column;gap:10px;';
      document.body.appendChild(c);
    }
    const t = document.createElement('div');
    t.style.cssText = 'display:flex;align-items:center;gap:12px;background:#0B2140;color:white;border-radius:12px;padding:14px 18px;box-shadow:0 8px 28px rgba(11,33,64,.2);font-size:13.5px;font-weight:500;animation:toastIn .3s ease;max-width:320px;font-family:DM Sans,sans-serif';
    t.innerHTML = `<span style="font-size:20px">${icon}</span><span>${msg}</span>`;
    c.appendChild(t);
    setTimeout(() => { t.style.opacity = '0'; t.style.transition = '.3s'; setTimeout(() => t.remove(), 300); }, duration);
  },

  updateCartBadge(count) {
    document.querySelectorAll('.cart-badge,#cartBadge,#navCartBadge').forEach(el => {
      el.textContent = count;
      el.style.display = count > 0 ? 'flex' : 'none';
    });
  },

  updateNavUser() {
    const user = Auth.getUser();
    const area = document.getElementById('navAuthArea');
    if (!area) return;
    if (!user) {
      area.innerHTML = `<a href="login.html" style="font-size:13px;font-weight:600;color:#4A637A;text-decoration:none;padding:8px 16px;border-radius:8px;border:1.5px solid #C8D4E3;">Iniciar sesión</a>`;
      return;
    }
    const dashMap = {
      clinica:'dashboard-clinica.html', paciente:'dashboard-clinica.html',
      ejecutivo:'dashboard-ejecutivo.html', logistica:'dashboard-logistica.html',
      finanzas:'dashboard-finanzas.html', admin:'dashboard-admin.html'
    };
    const dash = dashMap[user.rol || user.tipo] || 'dashboard-clinica.html';
    area.innerHTML =
      `<a href="${dash}" style="font-size:13px;font-weight:600;color:#4A637A;text-decoration:none;padding:6px 12px;border-radius:8px;background:#EEF2F7;">👤 ${(user.nombre || '').split(' ')[0]}</a>` +
      `<button onclick="Auth.logout()" style="padding:6px 13px;border-radius:8px;font-size:13px;font-weight:600;background:#FEE2E2;color:#DC2626;border:none;cursor:pointer;">Cerrar sesión</button>`;
  },

  requireLogin(redirectUrl = 'login.html') {
    if (!Auth.isLoggedIn()) { window.location.href = redirectUrl; return false; }
    return true;
  }
};

/* ============================================================
   AUTO-INIT
============================================================ */
document.addEventListener('DOMContentLoaded', async () => {
  MedistockUI.updateNavUser();
  const carrito = await CarritoAPI.ver();
  MedistockUI.updateCartBadge(carrito?.total_items || 0);
  if (Auth.isLoggedIn()) {
    const user = await AuthAPI.me();
    if (!user) Auth.logout();
    else MedistockUI.updateNavUser();
  }
});

const _ts = document.createElement('style');
_ts.textContent = '@keyframes toastIn{from{opacity:0;transform:translateY(20px)}to{opacity:1;transform:translateY(0)}}';
document.head.appendChild(_ts);
