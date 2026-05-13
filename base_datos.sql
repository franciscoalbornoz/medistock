-- ============================================================
-- MEDSTOCK — Base de datos completa
-- Importar en phpMyAdmin: selecciona la BD "medistock" → Importar → este archivo
-- ============================================================

SET SQL_MODE = "NO_AUTO_VALUE_ON_ZERO";
START TRANSACTION;
SET time_zone = "+00:00";
SET NAMES utf8mb4;

-- ============================================================
-- TABLA: categoria
-- ============================================================
CREATE TABLE IF NOT EXISTS `categoria` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `nombre_categoria` varchar(50) NOT NULL,
  `descripcion` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT IGNORE INTO `categoria` (`id`, `nombre_categoria`, `descripcion`) VALUES
(1, 'JERINGAS',    'Todo tipo de jeringas'),
(2, 'SUEROS',      'Todo tipo de sueros'),
(3, 'TERMOMETROS', 'Todo tipo de termómetros');

-- ============================================================
-- TABLA: region
-- ============================================================
CREATE TABLE IF NOT EXISTS `region` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `nombre` varchar(100) NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT IGNORE INTO `region` (`id`, `nombre`) VALUES
(1, 'METROPOLITANA'),
(2, 'BIO BIO');

-- ============================================================
-- TABLA: comuna
-- ============================================================
CREATE TABLE IF NOT EXISTS `comuna` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `region_id` int(11) NOT NULL,
  `nombre` varchar(100) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `region_id` (`region_id`),
  CONSTRAINT `fk_comuna_region` FOREIGN KEY (`region_id`) REFERENCES `region` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT IGNORE INTO `comuna` (`id`, `region_id`, `nombre`) VALUES
(1, 1, 'PROVIDENCIA'),
(2, 1, 'NUNOA');

-- ============================================================
-- TABLA: clientes  (usuarios del sistema)
-- ============================================================
CREATE TABLE IF NOT EXISTS `clientes` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `nombre` varchar(100) NOT NULL,
  `email` varchar(150) NOT NULL,
  `contrasena` varchar(255) NOT NULL,
  `telefono` varchar(20) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Clientes de ejemplo (contraseña en texto plano para pruebas iniciales)
-- Cuando el usuario se registre desde la web, se guarda hasheada
INSERT IGNORE INTO `clientes` (`id`, `nombre`, `email`, `contrasena`, `telefono`) VALUES
(1, 'JEISON LOPEZ', 'JEISONLOPEZ@GMAIL.COM', 'CONTRASENAXDXD', '99401821'),
(2, 'MARIA JUANA',  'MARI@GMAIL.COM',         'MARIMBA123',     '9966662');

-- ============================================================
-- TABLA: direcciones
-- ============================================================
CREATE TABLE IF NOT EXISTS `direcciones` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `cliente_id` int(11) NOT NULL,
  `comuna_id` int(11) NOT NULL,
  `calle` varchar(150) NOT NULL,
  `nro_calle` varchar(10) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `cliente_id` (`cliente_id`),
  KEY `comuna_id` (`comuna_id`),
  CONSTRAINT `fk_dir_cliente` FOREIGN KEY (`cliente_id`) REFERENCES `clientes` (`id`),
  CONSTRAINT `fk_dir_comuna`  FOREIGN KEY (`comuna_id`)  REFERENCES `comuna` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT IGNORE INTO `direcciones` (`id`, `cliente_id`, `comuna_id`, `calle`, `nro_calle`) VALUES
(1, 1, 1, 'antonio varas', '666'),
(2, 2, 2, 'av grecia',     '666');

-- ============================================================
-- TABLA: producto
-- NOTA: imagen_nombre es el nombre del archivo en la carpeta /imagenes/
--       Ejemplo: "jeringa.jpeg" → el HTML la carga como imagenes/jeringa.jpeg
-- ============================================================
CREATE TABLE IF NOT EXISTS `producto` (
  `id_producto` int(11) NOT NULL AUTO_INCREMENT,
  `nombre_producto` varchar(100) NOT NULL,
  `descripcion` text DEFAULT NULL,
  `categoria_id` int(11) DEFAULT NULL,
  `stock_minimo` int(11) NOT NULL DEFAULT 10,
  `imagen_nombre` varchar(150) DEFAULT NULL COMMENT 'Nombre del archivo en carpeta /imagenes/',
  PRIMARY KEY (`id_producto`),
  KEY `categoria_id` (`categoria_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT IGNORE INTO `producto` (`id_producto`, `nombre_producto`, `descripcion`, `categoria_id`, `stock_minimo`, `imagen_nombre`) VALUES
(1, 'Jeringa de Insulina BD Ultra Fine 1 ml 30GX 8MM - Caja 100 unidades',
   'Jeringa de insulina de 1 ML con aguja fija 30GX - 8MM. Graduación de 2 en 2 unidades. Aguja de acero inoxidable, totalmente siliconizada y corte trifacetado.',
   1, 20, 'insulina.jpeg'),
(2, 'Suero Fisiológico 0,9% Estéril 100 ml',
   'Solución isotónica de cloruro de sodio (NaCl) estéril, segura para limpiar heridas, irrigar mucosas y realizar higiene nasal.',
   2, 15, 'suero.jpeg'),
(3, 'Termómetro Digital Celeste Punta Flexible lectura rápida',
   'Termómetro Digital Celeste Punta Flexible. Lectura rápida en 8 segundos. Pantalla LCD. Apagado automático y alarma sonora. Resistente al agua.',
   3, 10, 'termometro.jpeg');

-- ============================================================
-- TABLA: precio
-- ============================================================
CREATE TABLE IF NOT EXISTS `precio` (
  `id_producto` int(11) NOT NULL,
  `precio_base` int(11) NOT NULL,
  `precio_venta` int(11) NOT NULL,
  PRIMARY KEY (`id_producto`),
  CONSTRAINT `fk_precio_producto` FOREIGN KEY (`id_producto`) REFERENCES `producto` (`id_producto`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT IGNORE INTO `precio` (`id_producto`, `precio_base`, `precio_venta`) VALUES
(1, 2000,  1500),
(2, 1000,   500),
(3, 15000, 10000);

-- ============================================================
-- TABLA: sucursal
-- ============================================================
CREATE TABLE IF NOT EXISTS `sucursal` (
  `id_sucursal` int(3) NOT NULL AUTO_INCREMENT,
  `sucursal` varchar(120) NOT NULL,
  PRIMARY KEY (`id_sucursal`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT IGNORE INTO `sucursal` (`id_sucursal`, `sucursal`) VALUES
(1, 'Sucursal_Providencia'),
(2, 'Sucursal_Centro'),
(3, 'Sucursal_Sur');

-- ============================================================
-- TABLA: stock
-- ============================================================
CREATE TABLE IF NOT EXISTS `stock` (
  `id_lote` int(11) NOT NULL,
  `id_producto` int(11) NOT NULL,
  `fecha_vencimiento` date NOT NULL,
  `cantidad` int(11) NOT NULL,
  `ubicacion` varchar(150) DEFAULT NULL,
  PRIMARY KEY (`id_lote`),
  KEY `id_producto` (`id_producto`),
  CONSTRAINT `fk_stock_productos` FOREIGN KEY (`id_producto`) REFERENCES `producto` (`id_producto`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT IGNORE INTO `stock` (`id_lote`, `id_producto`, `fecha_vencimiento`, `cantidad`, `ubicacion`) VALUES
(0,    1, '2028-12-31', 20, 'Sucursal_Providencia'),
(1202, 1, '2029-04-25', 30, 'Sucursal_Providencia'),
(1258, 2, '2026-04-22', 10, 'Sucursal_Sur'),
(4323, 3, '2031-08-14', 10, 'Sucursal_Sur'),
(6585, 3, '2036-04-30',  5, 'Sucursal_Centro');

-- ============================================================
-- TABLA: carrito  (creada automáticamente por el backend,
--                  pero la incluimos para que ya exista)
-- ============================================================
CREATE TABLE IF NOT EXISTS `carrito` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `cliente_id` int(11) NOT NULL,
  `producto_id` int(11) NOT NULL,
  `cantidad` int(11) NOT NULL DEFAULT 1,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_cliente_producto` (`cliente_id`, `producto_id`),
  CONSTRAINT `fk_carrito_cliente`  FOREIGN KEY (`cliente_id`)  REFERENCES `clientes` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_carrito_producto` FOREIGN KEY (`producto_id`) REFERENCES `producto` (`id_producto`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- ============================================================
-- TABLA: ordenes
-- ============================================================
CREATE TABLE IF NOT EXISTS `ordenes` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `numero_orden` varchar(30) NOT NULL,
  `cliente_id` int(11) NOT NULL,
  `fecha` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `estado` varchar(30) NOT NULL DEFAULT 'pendiente',
  `subtotal_neto` int(11) NOT NULL DEFAULT 0,
  `iva` int(11) NOT NULL DEFAULT 0,
  `total` int(11) NOT NULL DEFAULT 0,
  `tipo_despacho` varchar(30) DEFAULT 'normal',
  PRIMARY KEY (`id`),
  UNIQUE KEY `numero_orden` (`numero_orden`),
  KEY `cliente_id` (`cliente_id`),
  CONSTRAINT `fk_orden_cliente` FOREIGN KEY (`cliente_id`) REFERENCES `clientes` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- ============================================================
-- TABLA: orden_detalle
-- ============================================================
CREATE TABLE IF NOT EXISTS `orden_detalle` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `orden_id` int(11) NOT NULL,
  `producto_id` int(11) NOT NULL,
  `cantidad` int(11) NOT NULL,
  `precio_unitario` int(11) NOT NULL,
  `subtotal` int(11) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `orden_id` (`orden_id`),
  KEY `producto_id` (`producto_id`),
  CONSTRAINT `fk_detalle_orden`    FOREIGN KEY (`orden_id`)    REFERENCES `ordenes` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_detalle_producto` FOREIGN KEY (`producto_id`) REFERENCES `producto` (`id_producto`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

COMMIT;

-- ============================================================
-- CORRECCIÓN: actualizar imagen_nombre para suero y termómetro
-- (necesario si la BD ya existía con NULL en esos campos)
-- ============================================================
UPDATE `producto` SET `imagen_nombre` = 'suero.jpeg'      WHERE `id_producto` = 2 AND (`imagen_nombre` IS NULL OR `imagen_nombre` = '');
UPDATE `producto` SET `imagen_nombre` = 'termometro.jpeg' WHERE `id_producto` = 3 AND (`imagen_nombre` IS NULL OR `imagen_nombre` = '');

-- ============================================================
-- CÓMO AGREGAR PRODUCTOS NUEVOS DESDE PHPMYADMIN:
--
-- 1. Ve a la tabla "producto" → Insertar
--    - nombre_producto: nombre del producto
--    - descripcion: descripción larga
--    - categoria_id: 1=Jeringas, 2=Sueros, 3=Termómetros
--    - stock_minimo: cantidad mínima antes de alerta
--    - imagen_nombre: nombre del archivo JPG/PNG que copiaste en /imagenes/
--
-- 2. Ve a la tabla "precio" → Insertar
--    - id_producto: mismo id del producto que creaste
--    - precio_base: precio de costo
--    - precio_venta: precio que ve el cliente
--
-- 3. Ve a la tabla "stock" → Insertar
--    - id_lote: número único de lote
--    - id_producto: id del producto
--    - fecha_vencimiento: AAAA-MM-DD
--    - cantidad: unidades disponibles
--    - ubicacion: Sucursal_Providencia / Sucursal_Centro / Sucursal_Sur
--
-- El catálogo web se actualiza AUTOMÁTICAMENTE al recargar la página.
-- ============================================================
