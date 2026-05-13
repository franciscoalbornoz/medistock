@echo off
chcp 65001 >nul
title MediStock — Servidor

echo.
echo  ╔══════════════════════════════════════════╗
echo  ║       MEDSTOCK — Iniciando sistema       ║
echo  ╚══════════════════════════════════════════╝
echo.

:: ── Verificar Python ───────────────────────────────────────
python --version >nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Python no encontrado.
    echo  Descarga Python desde: https://www.python.org/downloads/
    echo  Marca la casilla "Add Python to PATH" al instalar.
    echo.
    pause
    exit /b 1
)
echo  [OK] Python encontrado

:: ── Instalar dependencias si no están ─────────────────────
echo  [INFO] Verificando dependencias Python...
pip show fastapi >nul 2>&1
if errorlevel 1 (
    echo  [INFO] Instalando dependencias (solo la primera vez)...
    pip install fastapi uvicorn pymysql --quiet
    if errorlevel 1 (
        echo  [ERROR] No se pudieron instalar las dependencias.
        echo  Intenta manualmente: pip install fastapi uvicorn pymysql
        pause
        exit /b 1
    )
)
echo  [OK] Dependencias listas

:: ── Recordatorio XAMPP ────────────────────────────────────
echo.
echo  ╔══════════════════════════════════════════╗
echo  ║  IMPORTANTE: XAMPP debe estar corriendo  ║
echo  ║  con Apache y MySQL activados.           ║
echo  ╚══════════════════════════════════════════╝
echo.
echo  Presiona cualquier tecla cuando XAMPP esté listo...
pause >nul

:: ── Iniciar servidor ──────────────────────────────────────
echo.
echo  [OK] Iniciando servidor MediStock en http://localhost:8000
echo  [OK] Para abrir la tienda: abre login.html en tu navegador
echo.
echo  ─────────────────────────────────────────────
echo   Presiona Ctrl+C en esta ventana para detener
echo  ─────────────────────────────────────────────
echo.

python main.py

echo.
echo  El servidor se detuvo.
pause
