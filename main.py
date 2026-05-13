import pymysql
from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from datetime import date, datetime, timedelta
from typing import Optional, List
import uvicorn
import hashlib
import secrets
import json
import requests as http_requests
import os
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="MediStock API", version="2.0")

# ============================================================
# CORS — permite que los HTML abran el API desde el navegador
# ============================================================
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Servir imágenes de productos como archivos estáticos
_IMAGENES_DIR = os.path.join(os.path.dirname(__file__), "imagenes")
if os.path.isdir(_IMAGENES_DIR):
    app.mount("/imagenes", StaticFiles(directory=_IMAGENES_DIR), name="imagenes")

# ============================================================
# WEBPAY PLUS — Integración (ambiente de integración/pruebas)
# Credenciales oficiales de prueba de Transbank:
# commerce_code: 597055555532
# api_key: 579B532A7440BB0C9079DED94D31EA1615BACEB56610332264630D42D0A36B1C
# ============================================================
_WP_COMMERCE_CODE = "597055555532"
_WP_API_KEY       = "579B532A7440BB0C9079DED94D31EA1615BACEB56610332264630D42D0A36B1C"
_WP_BASE_URL      = "https://webpay3gint.transbank.cl"   # ambiente INTEGRACIÓN

def _wp_headers():
    return {
        "Tbk-Api-Key-Id":     _WP_COMMERCE_CODE,
        "Tbk-Api-Key-Secret": _WP_API_KEY,
        "Content-Type":       "application/json",
    }

security = HTTPBearer(auto_error=False)

# ============================================================
# BASE DE DATOS  (XAMPP MySQL, igual que antes)
# ============================================================
def get_db():
    return pymysql.connect(
        host='localhost',
        user='root',
        password='',
        database='medistock',
        cursorclass=pymysql.cursors.DictCursor
    )

# ============================================================
# TOKENS SIMPLES (sin librería extra)
# Guardamos sesiones en memoria: { token: {cliente_id, nombre, email, rol} }
# ============================================================
_sesiones = {}   # token -> datos usuario

def crear_token(datos: dict) -> str:
    token = secrets.token_hex(32)
    _sesiones[token] = datos
    return token

def get_usuario_actual(creds: HTTPAuthorizationCredentials = Depends(security)):
    if not creds:
        return None
    token = creds.credentials
    return _sesiones.get(token)

def require_login(creds: HTTPAuthorizationCredentials = Depends(security)):
    usuario = get_usuario_actual(creds)
    if not usuario:
        raise HTTPException(status_code=401, detail="Debes iniciar sesión")
    return usuario

def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()

# ============================================================
# MODELOS PYDANTIC
# ============================================================
class LoginBody(BaseModel):
    email: str
    password: str

class RegistroBody(BaseModel):
    nombre: str
    email: str
    password: str
    telefono: Optional[str] = None
    tipo: Optional[str] = "paciente"  # rol del usuario

class AgregarCarritoBody(BaseModel):
    producto_id: int
    cantidad: int = 1

class ActualizarCarritoBody(BaseModel):
    cantidad: int

class CrearOrdenBody(BaseModel):
    tipo_despacho: Optional[str] = "normal"

# Para stock (mantiene compatibilidad con stock.zip)
class LoteNuevo(BaseModel):
    id_lote: int
    id_producto: int
    fecha_vencimiento: date
    cantidad: int
    ubicacion: Optional[str] = None

class CantidadSumar(BaseModel):
    cantidad_a_sumar: int

class CantidadRestar(BaseModel):
    cantidad_a_restar: int

# ============================================================
# ==================  AUTH  ==================================
# ============================================================

@app.post("/api/auth/login")
def login(body: LoginBody):
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute(
                "SELECT id, nombre, email, contrasena, telefono FROM clientes WHERE email = %s",
                (body.email,)
            )
            cliente = cur.fetchone()
            if not cliente:
                raise HTTPException(status_code=400, detail="Email o contraseña incorrectos")

            # Acepta contraseña en texto plano (como están en tu BD) o hasheada
            pw_ok = (body.password == cliente["contrasena"] or
                     hash_password(body.password) == cliente["contrasena"])
            if not pw_ok:
                raise HTTPException(status_code=400, detail="Email o contraseña incorrectos")

            datos = {
                "id": cliente["id"],
                "nombre": cliente["nombre"],
                "email": cliente["email"],
                "telefono": cliente["telefono"],
                "rol": "paciente"
            }
            token = crear_token(datos)
            return {
                "access_token": token,
                "usuario": datos
            }
    finally:
        db.close()


@app.post("/api/auth/registro")
def registro(body: RegistroBody):
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute("SELECT id FROM clientes WHERE email = %s", (body.email,))
            if cur.fetchone():
                raise HTTPException(status_code=400, detail="Ya existe una cuenta con ese email")

            # Guardamos la contraseña hasheada
            pw_hash = hash_password(body.password)
            cur.execute(
                "INSERT INTO clientes (nombre, email, contrasena, telefono) VALUES (%s, %s, %s, %s)",
                (body.nombre.upper(), body.email.upper(), pw_hash, body.telefono)
            )
            db.commit()
            nuevo_id = cur.lastrowid

            datos = {
                "id": nuevo_id,
                "nombre": body.nombre.upper(),
                "email": body.email.upper(),
                "telefono": body.telefono,
                "rol": "paciente"
            }
            token = crear_token(datos)
            return {
                "access_token": token,
                "usuario": datos
            }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.get("/api/auth/me")
def me(usuario=Depends(require_login)):
    return usuario


# ============================================================
# ==================  PRODUCTOS  =============================
# ============================================================

@app.get("/api/productos")
def listar_productos(categoria: Optional[str] = None, buscar: Optional[str] = None):
    """
    Devuelve productos desde MySQL con su stock y precio.
    El catálogo se actualiza solo al agregar/editar en phpMyAdmin.
    """
    db = get_db()
    try:
        with db.cursor() as cur:
            sql = """
                SELECT
                    p.id_producto   AS id,
                    p.nombre_producto AS nombre,
                    p.descripcion,
                    p.stock_minimo,
                    c.nombre_categoria AS categoria_nombre,
                    pr.precio_venta AS precio,
                    pr.precio_base  AS precio_old,
                    IFNULL(SUM(s.cantidad), 0) AS stock_total,
                    p.imagen_nombre
                FROM producto p
                LEFT JOIN categoria c  ON p.categoria_id = c.id
                LEFT JOIN precio   pr  ON p.id_producto  = pr.id_producto
                LEFT JOIN stock    s   ON p.id_producto  = s.id_producto
                WHERE 1=1
            """
            params = []
            if categoria:
                sql += " AND LOWER(c.nombre_categoria) = LOWER(%s)"
                params.append(categoria)
            if buscar:
                sql += " AND p.nombre_producto LIKE %s"
                params.append(f"%{buscar}%")
            sql += " GROUP BY p.id_producto ORDER BY p.id_producto"

            cur.execute(sql, params)
            rows = cur.fetchall()

            productos = []
            for r in rows:
                stock = int(r["stock_total"])
                minimo = r["stock_minimo"]
                if stock == 0:
                    status = "out"
                elif stock <= minimo:
                    status = "low"
                else:
                    status = "ok"

                productos.append({
                    "id": r["id"],
                    "nombre": r["nombre"],
                    "descripcion": r["descripcion"],
                    "categoria_nombre": r["categoria_nombre"],
                    "precio": r["precio"] or 0,
                    "precio_old": r["precio_old"] if r["precio_old"] != r["precio"] else None,
                    "stock_total": stock,
                    "stock_minimo": minimo,
                    "stock_status": status,
                    "imagen_nombre": r["imagen_nombre"],  # nombre del archivo en /imagenes/
                    "imagen_url": None,  # sin servidor de imágenes externo
                    "sku": f"MS-{r['id']:04d}",
                    "es_nuevo": False
                })

            return {"productos": productos, "total": len(productos)}
    finally:
        db.close()


@app.get("/api/productos/categorias")
def listar_categorias():
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute("SELECT id, nombre_categoria, descripcion FROM categoria ORDER BY nombre_categoria")
            return cur.fetchall()
    finally:
        db.close()


# ============================================================
# ==================  CARRITO  ===============================
# Carrito guardado en MySQL por cliente_id
# ============================================================

def _init_carrito_tabla(db):
    """Crea la tabla carrito si no existe (se ejecuta una vez)."""
    with db.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS carrito (
                id          INT AUTO_INCREMENT PRIMARY KEY,
                cliente_id  INT NOT NULL,
                producto_id INT NOT NULL,
                cantidad    INT NOT NULL DEFAULT 1,
                FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE,
                FOREIGN KEY (producto_id) REFERENCES producto(id_producto) ON DELETE CASCADE,
                UNIQUE KEY uq_cliente_producto (cliente_id, producto_id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """)
        db.commit()


def _calcular_carrito(db, cliente_id: int) -> dict:
    with db.cursor() as cur:
        cur.execute("""
            SELECT
                c.id, c.producto_id, c.cantidad,
                p.nombre_producto AS nombre,
                p.imagen_nombre,
                pr.precio_venta AS precio,
                IFNULL(SUM(s.cantidad),0) AS stock_disponible
            FROM carrito c
            JOIN producto p  ON c.producto_id = p.id_producto
            LEFT JOIN precio pr ON c.producto_id = pr.id_producto
            LEFT JOIN stock s   ON c.producto_id = s.id_producto
            WHERE c.cliente_id = %s
            GROUP BY c.id, c.producto_id, c.cantidad, p.nombre_producto, p.imagen_nombre, pr.precio_venta
        """, (cliente_id,))
        rows = cur.fetchall()

    items = []
    subtotal_neto = 0
    total_items = 0
    for r in rows:
        precio = r["precio"] or 0
        qty = r["cantidad"]
        subtotal = precio * qty
        subtotal_neto += subtotal
        total_items += qty
        items.append({
            "id": r["id"],
            "producto_id": r["producto_id"],
            "producto_detalle": {
                "id": r["producto_id"],
                "nombre": r["nombre"],
                "precio": precio,
                "imagen_nombre": r["imagen_nombre"],
                "imagen_url": None,
                "stock_disponible": int(r["stock_disponible"])
            },
            "cantidad": qty,
            "subtotal": subtotal
        })

    iva = round(subtotal_neto * 0.19)
    return {
        "items": items,
        "total_items": total_items,
        "subtotal_neto": subtotal_neto,
        "iva": iva,
        "total_con_iva": subtotal_neto + iva
    }


@app.get("/api/carrito")
def ver_carrito(usuario=Depends(require_login)):
    db = get_db()
    try:
        _init_carrito_tabla(db)
        return _calcular_carrito(db, usuario["id"])
    finally:
        db.close()


@app.post("/api/carrito/agregar")
def agregar_al_carrito(body: AgregarCarritoBody, usuario=Depends(require_login)):
    db = get_db()
    try:
        _init_carrito_tabla(db)
        with db.cursor() as cur:
            # Verificar stock disponible
            cur.execute(
                "SELECT IFNULL(SUM(cantidad),0) AS stock FROM stock WHERE id_producto = %s",
                (body.producto_id,)
            )
            row = cur.fetchone()
            stock_disp = int(row["stock"]) if row else 0

            # Ver cuánto ya tiene en carrito
            cur.execute(
                "SELECT cantidad FROM carrito WHERE cliente_id=%s AND producto_id=%s",
                (usuario["id"], body.producto_id)
            )
            existing = cur.fetchone()
            qty_actual = existing["cantidad"] if existing else 0

            if qty_actual + body.cantidad > stock_disp:
                raise HTTPException(
                    status_code=400,
                    detail=f"Stock insuficiente. Disponible: {stock_disp}, en tu carrito: {qty_actual}"
                )

            if existing:
                cur.execute(
                    "UPDATE carrito SET cantidad = cantidad + %s WHERE cliente_id=%s AND producto_id=%s",
                    (body.cantidad, usuario["id"], body.producto_id)
                )
            else:
                cur.execute(
                    "INSERT INTO carrito (cliente_id, producto_id, cantidad) VALUES (%s,%s,%s)",
                    (usuario["id"], body.producto_id, body.cantidad)
                )
            db.commit()

        carrito = _calcular_carrito(db, usuario["id"])
        return {**carrito, "mensaje": "Producto agregado al carrito"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.put("/api/carrito/actualizar/{item_id}")
def actualizar_carrito(item_id: int, body: ActualizarCarritoBody, usuario=Depends(require_login)):
    db = get_db()
    try:
        _init_carrito_tabla(db)
        with db.cursor() as cur:
            if body.cantidad <= 0:
                cur.execute("DELETE FROM carrito WHERE id=%s AND cliente_id=%s", (item_id, usuario["id"]))
            else:
                cur.execute(
                    "UPDATE carrito SET cantidad=%s WHERE id=%s AND cliente_id=%s",
                    (body.cantidad, item_id, usuario["id"])
                )
            db.commit()
        return _calcular_carrito(db, usuario["id"])
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.delete("/api/carrito/eliminar/{item_id}")
def eliminar_del_carrito(item_id: int, usuario=Depends(require_login)):
    db = get_db()
    try:
        _init_carrito_tabla(db)
        with db.cursor() as cur:
            cur.execute("DELETE FROM carrito WHERE id=%s AND cliente_id=%s", (item_id, usuario["id"]))
            db.commit()
        return _calcular_carrito(db, usuario["id"])
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.delete("/api/carrito/vaciar")
def vaciar_carrito(usuario=Depends(require_login)):
    db = get_db()
    try:
        _init_carrito_tabla(db)
        with db.cursor() as cur:
            cur.execute("DELETE FROM carrito WHERE cliente_id=%s", (usuario["id"],))
            db.commit()
        return {"mensaje": "Carrito vaciado"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


# ============================================================
# ==================  ÓRDENES  ===============================
# Cuando el cliente confirma la compra, se crea una orden
# y se descuenta el stock automáticamente (FEFO)
# ============================================================

def _init_ordenes_tabla(db):
    with db.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS ordenes (
                id              INT AUTO_INCREMENT PRIMARY KEY,
                numero_orden    VARCHAR(30) UNIQUE NOT NULL,
                cliente_id      INT NOT NULL,
                fecha           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                estado          VARCHAR(30) NOT NULL DEFAULT 'pendiente',
                subtotal_neto   INT NOT NULL DEFAULT 0,
                iva             INT NOT NULL DEFAULT 0,
                total           INT NOT NULL DEFAULT 0,
                tipo_despacho   VARCHAR(30) DEFAULT 'normal',
                FOREIGN KEY (cliente_id) REFERENCES clientes(id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS orden_detalle (
                id              INT AUTO_INCREMENT PRIMARY KEY,
                orden_id        INT NOT NULL,
                producto_id     INT NOT NULL,
                cantidad        INT NOT NULL,
                precio_unitario INT NOT NULL,
                subtotal        INT NOT NULL,
                FOREIGN KEY (orden_id)    REFERENCES ordenes(id) ON DELETE CASCADE,
                FOREIGN KEY (producto_id) REFERENCES producto(id_producto)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """)
        db.commit()


def _descontar_stock_fefo(cur, producto_id: int, cantidad: int):
    """Descuenta stock usando FEFO (primero en vencer, primero en salir)."""
    cur.execute(
        "SELECT id_lote, cantidad FROM stock WHERE id_producto=%s AND cantidad>0 ORDER BY fecha_vencimiento ASC",
        (producto_id,)
    )
    lotes = cur.fetchall()
    por_descontar = cantidad
    for lote in lotes:
        if por_descontar == 0:
            break
        if lote["cantidad"] <= por_descontar:
            cur.execute("DELETE FROM stock WHERE id_lote=%s", (lote["id_lote"],))
            por_descontar -= lote["cantidad"]
        else:
            cur.execute(
                "UPDATE stock SET cantidad = cantidad - %s WHERE id_lote=%s",
                (por_descontar, lote["id_lote"])
            )
            por_descontar = 0


@app.post("/api/ordenes/crear")
def crear_orden(body: CrearOrdenBody, usuario=Depends(require_login)):
    db = get_db()
    try:
        _init_carrito_tabla(db)
        _init_ordenes_tabla(db)

        carrito = _calcular_carrito(db, usuario["id"])
        if not carrito["items"]:
            raise HTTPException(status_code=400, detail="El carrito está vacío")

        numero_orden = f"MS-{usuario['id']}-{int(datetime.now().timestamp())}"

        with db.cursor() as cur:
            # Verificar stock para todos los productos antes de procesar
            for item in carrito["items"]:
                cur.execute(
                    "SELECT IFNULL(SUM(cantidad),0) AS total FROM stock WHERE id_producto=%s",
                    (item["producto_id"],)
                )
                stock_row = cur.fetchone()
                stock_disp = int(stock_row["total"]) if stock_row else 0
                if stock_disp < item["cantidad"]:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Stock insuficiente para '{item['producto_detalle']['nombre']}'. Disponible: {stock_disp}"
                    )

            # Crear la orden
            cur.execute("""
                INSERT INTO ordenes (numero_orden, cliente_id, estado, subtotal_neto, iva, total, tipo_despacho)
                VALUES (%s, %s, 'pagada', %s, %s, %s, %s)
            """, (
                numero_orden, usuario["id"],
                carrito["subtotal_neto"], carrito["iva"],
                carrito["total_con_iva"], body.tipo_despacho
            ))
            orden_id = cur.lastrowid

            # Insertar detalle y descontar stock
            for item in carrito["items"]:
                cur.execute("""
                    INSERT INTO orden_detalle (orden_id, producto_id, cantidad, precio_unitario, subtotal)
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    orden_id, item["producto_id"], item["cantidad"],
                    item["producto_detalle"]["precio"], item["subtotal"]
                ))
                # Descontar stock automáticamente (FEFO)
                _descontar_stock_fefo(cur, item["producto_id"], item["cantidad"])

            # Vaciar carrito
            cur.execute("DELETE FROM carrito WHERE cliente_id=%s", (usuario["id"],))
            db.commit()

        return {
            "numero_orden": numero_orden,
            "orden_id": orden_id,
            "estado": "pagada",
            "total": carrito["total_con_iva"],
            "mensaje": "Orden creada y stock descontado correctamente"
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.get("/api/ordenes")
def mis_ordenes(usuario=Depends(require_login)):
    db = get_db()
    try:
        _init_ordenes_tabla(db)
        with db.cursor() as cur:
            cur.execute("""
                SELECT o.id, o.numero_orden, o.fecha, o.estado, o.total, o.tipo_despacho
                FROM ordenes o
                WHERE o.cliente_id = %s
                ORDER BY o.fecha DESC
            """, (usuario["id"],))
            ordenes = cur.fetchall()
            for o in ordenes:
                o["fecha"] = str(o["fecha"])
        return {"ordenes": ordenes}
    finally:
        db.close()


# ============================================================
# ==================  STOCK (original de stock.zip)  =========
# Se mantienen todos los endpoints originales
# ============================================================

@app.get("/api/stock")
def obtener_stock():
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute("""
                SELECT s.id_lote, s.id_producto, p.nombre_producto, p.stock_minimo,
                       c.nombre_categoria, s.cantidad, s.fecha_vencimiento, s.ubicacion
                FROM stock s
                JOIN producto p ON s.id_producto = p.id_producto
                LEFT JOIN categoria c ON p.categoria_id = c.id
                ORDER BY s.id_producto, s.id_lote
            """)
            lotes = cur.fetchall()
            resumen = {}
            for lote in lotes:
                pid = lote["id_producto"]
                if pid not in resumen:
                    resumen[pid] = {
                        "id_producto": pid,
                        "nombre_producto": lote["nombre_producto"],
                        "categoria": lote["nombre_categoria"],
                        "stock_minimo": lote["stock_minimo"],
                        "stock_total_actual": 0,
                        "lotes": []
                    }
                resumen[pid]["stock_total_actual"] += lote["cantidad"]
                resumen[pid]["lotes"].append({
                    "id_lote": lote["id_lote"],
                    "cantidad": lote["cantidad"],
                    "fecha_vencimiento": str(lote["fecha_vencimiento"]),
                    "ubicacion": lote["ubicacion"]
                })
            return {"total_productos": len(resumen), "productos": list(resumen.values())}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.get("/api/stock/alertas/bajo-minimo")
def alertas_stock():
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute("""
                SELECT p.id_producto, p.nombre_producto, p.stock_minimo,
                       IFNULL(SUM(s.cantidad), 0) as stock_total_actual
                FROM producto p
                LEFT JOIN stock s ON p.id_producto = s.id_producto
                GROUP BY p.id_producto, p.nombre_producto, p.stock_minimo
                HAVING stock_total_actual <= p.stock_minimo
                ORDER BY stock_total_actual ASC
            """)
            alertas = cur.fetchall()
            for a in alertas:
                a["stock_total_actual"] = int(a["stock_total_actual"])
            return {"total_alertas": len(alertas), "productos_en_riesgo": alertas}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.get("/api/stock/producto/{id_producto}")
def stock_por_producto(id_producto: int):
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute("""
                SELECT p.id_producto, p.nombre_producto, p.stock_minimo, c.nombre_categoria
                FROM producto p LEFT JOIN categoria c ON p.categoria_id = c.id
                WHERE p.id_producto = %s
            """, (id_producto,))
            producto = cur.fetchone()
            if not producto:
                raise HTTPException(status_code=404, detail="Producto no encontrado")
            cur.execute(
                "SELECT id_lote, cantidad, fecha_vencimiento, ubicacion FROM stock WHERE id_producto=%s ORDER BY id_lote",
                (id_producto,)
            )
            lotes = cur.fetchall()
            for l in lotes:
                l["fecha_vencimiento"] = str(l["fecha_vencimiento"])
            return {
                **producto,
                "stock_total": sum(l["cantidad"] for l in lotes),
                "lotes": lotes
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.get("/api/stock/{id_lote}")
def obtener_lote(id_lote: int):
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute("""
                SELECT s.*, p.nombre_producto, c.nombre_categoria
                FROM stock s
                JOIN producto p ON s.id_producto = p.id_producto
                LEFT JOIN categoria c ON p.categoria_id = c.id
                WHERE s.id_lote = %s
            """, (id_lote,))
            lote = cur.fetchone()
            if not lote:
                raise HTTPException(status_code=404, detail="Lote no encontrado")
            lote["fecha_vencimiento"] = str(lote["fecha_vencimiento"])
            return lote
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.post("/api/stock", status_code=201)
def crear_lote(lote: LoteNuevo):
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute("SELECT id_lote FROM stock WHERE id_lote=%s", (lote.id_lote,))
            if cur.fetchone():
                raise HTTPException(status_code=400, detail=f"El lote {lote.id_lote} ya existe")
            cur.execute(
                "INSERT INTO stock (id_lote, id_producto, fecha_vencimiento, cantidad, ubicacion) VALUES (%s,%s,%s,%s,%s)",
                (lote.id_lote, lote.id_producto, lote.fecha_vencimiento, lote.cantidad, lote.ubicacion)
            )
            db.commit()
            return {"mensaje": "Lote registrado", "id_lote": lote.id_lote}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.patch("/api/stock/{id_lote}/agregar")
def agregar_stock(id_lote: int, datos: CantidadSumar):
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute("UPDATE stock SET cantidad = cantidad + %s WHERE id_lote=%s", (datos.cantidad_a_sumar, id_lote))
            db.commit()
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Lote no encontrado")
            return {"mensaje": f"Se agregaron {datos.cantidad_a_sumar} unidades al lote {id_lote}"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.patch("/api/stock/{id_lote}/rebajar")
def rebajar_stock(id_lote: int, datos: CantidadRestar):
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute("""
                SELECT s.cantidad AS stock_lote, s.id_producto, p.stock_minimo,
                       (SELECT SUM(cantidad) FROM stock WHERE id_producto = s.id_producto) AS stock_total
                FROM stock s JOIN producto p ON s.id_producto = p.id_producto
                WHERE s.id_lote = %s
            """, (id_lote,))
            res = cur.fetchone()
            if not res:
                raise HTTPException(status_code=404, detail="Lote no encontrado")
            if res["stock_lote"] < datos.cantidad_a_restar:
                raise HTTPException(status_code=400, detail="Stock insuficiente en el lote")
            if res["stock_total"] - datos.cantidad_a_restar < res["stock_minimo"]:
                raise HTTPException(status_code=400, detail="Operación denegaría el stock mínimo")
            cur.execute("UPDATE stock SET cantidad = cantidad - %s WHERE id_lote=%s", (datos.cantidad_a_restar, id_lote))
            db.commit()
            return {"mensaje": f"Se rebajaron {datos.cantidad_a_restar} unidades del lote {id_lote}"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.patch("/api/stock/producto/{id_producto}/rebajar-automatico")
def rebajar_automatico(id_producto: int, datos: CantidadRestar):
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute("""
                SELECT p.stock_minimo, IFNULL(SUM(s.cantidad),0) AS stock_total
                FROM producto p LEFT JOIN stock s ON p.id_producto = s.id_producto
                WHERE p.id_producto = %s GROUP BY p.id_producto, p.stock_minimo
            """, (id_producto,))
            res = cur.fetchone()
            if not res:
                raise HTTPException(status_code=404, detail="Producto no encontrado")
            if res["stock_total"] < datos.cantidad_a_restar:
                raise HTTPException(status_code=400, detail="Stock insuficiente")
            if res["stock_total"] - datos.cantidad_a_restar < res["stock_minimo"]:
                raise HTTPException(status_code=400, detail="Operación rompería el stock mínimo")
            _descontar_stock_fefo(cur, id_producto, datos.cantidad_a_restar)
            db.commit()
            return {
                "mensaje": "Stock descontado (FEFO)",
                "producto_id": id_producto,
                "cantidad_descontada": datos.cantidad_a_restar,
                "stock_restante": int(res["stock_total"]) - datos.cantidad_a_restar
            }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


# ============================================================
# ==================  WEBPAY PLUS  ===========================
# Flujo: frontend llama /api/webpay/iniciar →
#        redirige al portal Transbank →
#        Transbank redirige a webpay-retorno.html?token_ws=XXX →
#        frontend llama /api/webpay/confirmar con el token
# ============================================================

class WebpayIniciarBody(BaseModel):
    return_url: str                          # URL de retorno que enviará el frontend
    tipo_despacho: Optional[str] = "normal"

class WebpayConfirmarBody(BaseModel):
    token_ws: str

@app.post("/api/webpay/iniciar")
def webpay_iniciar(body: WebpayIniciarBody, usuario=Depends(require_login)):
    """Crea una transacción Webpay Plus y devuelve la URL + token para redirigir."""
    db = get_db()
    try:
        _init_carrito_tabla(db)
        carrito = _calcular_carrito(db, usuario["id"])
        if not carrito["items"]:
            raise HTTPException(status_code=400, detail="El carrito está vacío")

        buy_order = f"MS-{usuario['id']}-{int(datetime.now().timestamp())}"
        session_id = secrets.token_hex(10)
        amount    = carrito["total_con_iva"]

        payload = {
            "buy_order":  buy_order,
            "session_id": session_id,
            "amount":     amount,
            "return_url": body.return_url,
        }
        r = http_requests.post(
            f"{_WP_BASE_URL}/rswebpaytransaction/api/webpay/v1.2/transactions",
            headers=_wp_headers(),
            json=payload,
            timeout=15,
        )
        if r.status_code not in (200, 201):
            raise HTTPException(status_code=502,
                detail=f"Transbank rechazó la solicitud: {r.status_code} — {r.text}")

        data = r.json()
        # Guardar buy_order temporal para asociar al confirmar
        _sesiones[f"wp_{data['token']}"] = {
            "buy_order":    buy_order,
            "cliente_id":   usuario["id"],
            "tipo_despacho": body.tipo_despacho,
            "carrito":       carrito,
        }
        return {"token": data["token"], "url": data["url"]}

    finally:
        db.close()


@app.post("/api/webpay/confirmar")
def webpay_confirmar(body: WebpayConfirmarBody, usuario=Depends(require_login)):
    """Confirma la transacción con Transbank y, si fue aprobada, crea la orden."""
    r = http_requests.put(
        f"{_WP_BASE_URL}/rswebpaytransaction/api/webpay/v1.2/transactions/{body.token_ws}",
        headers=_wp_headers(),
        timeout=15,
    )
    if r.status_code not in (200, 201):
        raise HTTPException(status_code=502,
            detail=f"Error al confirmar con Transbank: {r.status_code} — {r.text}")

    tx = r.json()

    # Solo crear orden si fue aprobada (response_code == 0)
    if tx.get("response_code") != 0:
        return {**tx, "orden_creada": False,
                "mensaje": f"Transacción rechazada (código {tx.get('response_code')})"}

    # Recuperar datos guardados en el paso iniciar
    ctx = _sesiones.pop(f"wp_{body.token_ws}", None)
    tipo_despacho = (ctx or {}).get("tipo_despacho", "normal")

    # Crear la orden en la base de datos
    db = get_db()
    try:
        _init_carrito_tabla(db)
        _init_ordenes_tabla(db)

        carrito = _calcular_carrito(db, usuario["id"])
        if not carrito["items"]:
            # El carrito ya se vació o la sesión expiró
            return {**tx, "orden_creada": False,
                    "mensaje": "Pago aprobado pero el carrito estaba vacío"}

        numero_orden = tx.get("buy_order") or f"MS-{usuario['id']}-{int(datetime.now().timestamp())}"

        with db.cursor() as cur:
            # Verificar stock
            for item in carrito["items"]:
                cur.execute(
                    "SELECT IFNULL(SUM(cantidad),0) AS total FROM stock WHERE id_producto=%s",
                    (item["producto_id"],))
                stock_row = cur.fetchone()
                stock_disp = int(stock_row["total"]) if stock_row else 0
                if stock_disp < item["cantidad"]:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Stock insuficiente para '{item['producto_detalle']['nombre']}'")

            cur.execute("""
                INSERT INTO ordenes (numero_orden, cliente_id, estado, subtotal_neto, iva, total, tipo_despacho)
                VALUES (%s, %s, 'pagada', %s, %s, %s, %s)
            """, (
                numero_orden, usuario["id"],
                carrito["subtotal_neto"], carrito["iva"],
                carrito["total_con_iva"], tipo_despacho,
            ))
            orden_id = cur.lastrowid

            for item in carrito["items"]:
                cur.execute("""
                    INSERT INTO orden_detalle (orden_id, producto_id, cantidad, precio_unitario, subtotal)
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    orden_id, item["producto_id"], item["cantidad"],
                    item["producto_detalle"]["precio"], item["subtotal"],
                ))
                _descontar_stock_fefo(cur, item["producto_id"], item["cantidad"])

            cur.execute("DELETE FROM carrito WHERE cliente_id=%s", (usuario["id"],))
            db.commit()

        return {
            **tx,
            "orden_creada":  True,
            "numero_orden":  numero_orden,
            "orden_id":      orden_id,
            "estado":        "pagada",
            "mensaje":       "Pago aprobado y orden creada correctamente",
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


# ============================================================
# INICIO
# ============================================================
# ============================================================
# FRONTEND — Servir archivos HTML/CSS/JS desde el navegador
# Esto permite abrir http://localhost:8000/catalogo.html
# y evita los errores CORS que ocurren al usar file:///
# IMPORTANTE: este mount va AL FINAL para no interceptar rutas /api/
# ============================================================
_HTML_DIR = os.path.dirname(os.path.abspath(__file__))
app.mount("/", StaticFiles(directory=_HTML_DIR, html=True), name="frontend")


if __name__ == "__main__":
    print("\n" + "="*55)
    print("  MEDSTOCK — Backend corriendo")
    print("  http://localhost:8000")
    print("  Documentación API: http://localhost:8000/docs")
    print("="*55 + "\n")
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)


# ============================================================
# ENDPOINT ADICIONAL: listar clientes (para dashboard admin)
# ============================================================
@app.get("/api/auth/usuarios")
def listar_usuarios(usuario=Depends(require_login)):
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute("SELECT id, nombre, email, telefono FROM clientes ORDER BY nombre")
            clientes = cur.fetchall()
            return {"usuarios": [
                {"id": c["id"], "nombre": c["nombre"], "email": c["email"],
                 "telefono": c["telefono"], "rol": "paciente", "activo": True}
                for c in clientes
            ]}
    finally:
        db.close()
