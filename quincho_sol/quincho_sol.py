# -*- coding: utf-8 -*-
"""
QUINCHO SOL - Simulación de asoleamiento de un quincho con ventanas Velux
=========================================================================

Script para Blender (probado en 4.5 LTS y 5.3).

Qué hace:
  1. Construye un quincho paramétrico (piso, muro de la casa, pilares,
     techo de una agua con ventanas tipo Velux).
  2. Calcula la posición REAL del sol para tu latitud/longitud, fecha y hora
     de Chile (algoritmo NOAA, con horario de verano/invierno chileno).
  3. Agrega un panel "Quincho Sol" (tecla N en la vista 3D) para mover
     día, mes y hora con sliders y ver la sombra en vivo.
  4. Genera un MAPA DE HORAS DE SOL sobre el piso (cuántas horas de sol
     directo recibe cada punto en un día) y un CSV hora a hora.
  5. Genera renders automáticos para solsticios y equinoccios.

Cómo usarlo (resumen; ver README.md):
  - En Blender: pestaña "Scripting" > Abrir este archivo > botón ▶ (Run Script).
  - Por consola (sin abrir la interfaz), genera todo el estudio:
        blender -b -P quincho_sol.py -- --estudio --salida C:/ruta/salida

Todas las medidas en METROS. Edita la sección CONFIGURACIÓN.
"""

import bpy
import bmesh
import math
import os
import sys
import csv
import datetime as dt
from mathutils import Vector, Matrix

# =============================================================================
# CONFIGURACIÓN  (edita aquí)
# =============================================================================

# --- Ubicación ---------------------------------------------------------------
# Copia las coordenadas desde Google Maps: clic derecho sobre el quincho >
# aparecen dos números, ej: -33.3500, -70.5200  (latitud, longitud).
LATITUD = -33.3500     # Sur es negativo   (valor aproximado Lo Barnechea)
LONGITUD = -70.5200    # Oeste es negativo (valor aproximado Lo Barnechea)

# Huso horario: None = automático Chile continental
# (UTC-3 en verano: 1er domingo de septiembre -> 1er domingo de abril; UTC-4 el resto).
# Pon un número (ej. -4) para forzarlo.
UTC_OFFSET_FORZADO = None

# --- Orientación -------------------------------------------------------------
# Ángulo (en grados, sentido horario) desde el "arriba" del modelo (eje +Y de
# Blender) hasta el NORTE real. Si la flecha de norte del plano apunta hacia
# arriba = 0. Si apunta a la derecha = 90. Si apunta abajo = 180. A la
# izquierda = 270 (o -90).
# Por defecto (0): el frente abierto del quincho mira al NORTE y el muro de la
# casa queda al sur. Corrígelo con la flecha de norte de tus planos.
NORTE_GRADOS = 0.0

# --- Quincho (planta) ----------------------------------------------------------
# Sistema local: X = ancho (izquierda -> derecha), Y = fondo.
# Y = 0 es el lado del muro de la casa (lado ALTO del techo).
# Y = PROFUNDIDAD es el frente abierto (lado BAJO del techo).
ANCHO = 6.0            # m
PROFUNDIDAD = 4.0      # m

# --- Techo de una agua ---------------------------------------------------------
ALTURA_ALTA = 3.00     # m, altura inferior del techo en el muro de la casa
ALTURA_BAJA = 2.50     # m, altura inferior del techo en el frente
ESPESOR_TECHO = 0.15   # m
ALERO_FRENTE = 0.40    # m, cuánto sobresale el techo por el frente
ALERO_LADOS = 0.30     # m, cuánto sobresale a cada lado

# --- Ventanas Velux ------------------------------------------------------------
# Cada ventana: (x_centro, distancia_desde_muro, ancho, largo)
#   x_centro             : posición a lo ancho del quincho (desde el borde izquierdo)
#   distancia_desde_muro : distancia HORIZONTAL (en planta) desde el muro de la
#                          casa al centro de la ventana
#   ancho                : medida de la ventana a lo ancho (m)
#   largo                : medida de la ventana en el sentido de la pendiente (m)
# Medidas comerciales Velux típicas (ancho x largo, cm):
#   CK04 55x98 | MK04 78x98 | MK06 78x118 | MK08 78x140 | SK06 114x118 | SK08 114x140
VELUX = [
    (1.50, 1.80, 0.78, 1.40),   # MK08
    (3.00, 1.80, 0.78, 1.40),   # MK08
    (4.50, 1.80, 0.78, 1.40),   # MK08
]

# --- Muros y pilares -----------------------------------------------------------
# Lados: "fondo" (muro de la casa, Y=0), "frente" (Y=PROFUNDIDAD),
#        "izquierda" (X=0), "derecha" (X=ANCHO)
MUROS = ["fondo"]          # agrega "izquierda" o "derecha" si hay muros laterales
ESPESOR_MURO = 0.20
ALTURA_MURO_CASA = 3.60    # el muro de la casa puede ser más alto que el techo
PILAR_LADO = 0.15          # pilares cuadrados (m)
# Pilares en el frente: lista de posiciones X. None = solo esquinas.
PILARES_FRENTE_X = None

# --- Plano de referencia (opcional) -------------------------------------------
# Imagen (PNG/JPG) de la planta para calcar. Deja "" si no tienes.
PLANO_IMAGEN = ""          # ej: r"C:\Users\Alejandro\Documents\quincho\planta.png"
PLANO_ANCHO_REAL = 20.0    # ancho REAL (m) que representa la imagen completa
PLANO_POSICION = (0.0, 0.0)  # dónde queda el centro de la imagen (x, y)
PLANO_ROTACION = 0.0       # grados

# --- Estudio (renders + mapas) -------------------------------------------------
FECHA_INICIAL = (21, 12)        # (día, mes) que se carga al abrir
HORA_INICIAL = 16.0
FECHAS_ESTUDIO = [               # (día, mes, nombre)
    (21, 12, "Solsticio de verano"),
    (21, 3, "Equinoccio de otoño"),
    (21, 6, "Solsticio de invierno"),
]
HORAS_ESTUDIO = [9, 11, 13, 15, 17, 19]
RESOLUCION = (1280, 720)
MUESTRAS_CYCLES = 64
PASO_MAPA_M = 0.20          # resolución del mapa de sol (m)
PASO_MAPA_MIN = 10          # cada cuántos minutos se evalúa el sol
ANIO = None                 # None = año actual

# =============================================================================
# FIN DE LA CONFIGURACIÓN
# =============================================================================

COLECCION = "Quincho"


# -----------------------------------------------------------------------------
# Posición del sol (NOAA Solar Calculator)
# -----------------------------------------------------------------------------

def _primer_domingo(anio, mes):
    d = dt.date(anio, mes, 1)
    return d + dt.timedelta(days=(6 - d.weekday()) % 7)


def offset_chile(fecha):
    """UTC offset de Chile continental para una fecha (horas)."""
    if UTC_OFFSET_FORZADO is not None:
        return UTC_OFFSET_FORZADO
    fin_verano = _primer_domingo(fecha.year, 4)
    inicio_verano = _primer_domingo(fecha.year, 9)
    return -4 if fin_verano <= fecha < inicio_verano else -3


def posicion_sol(lat, lon, fecha, hora_local):
    """Devuelve (azimut, elevación) en grados.
    Azimut medido desde el norte, en sentido horario (90 = este, 270 = oeste).
    """
    off = offset_chile(fecha)
    base = dt.datetime(fecha.year, fecha.month, fecha.day, tzinfo=dt.timezone.utc)
    t_utc = base + dt.timedelta(hours=hora_local - off)
    jd = t_utc.timestamp() / 86400.0 + 2440587.5
    T = (jd - 2451545.0) / 36525.0

    rad, deg = math.radians, math.degrees
    L0 = (280.46646 + T * (36000.76983 + T * 0.0003032)) % 360
    M = 357.52911 + T * (35999.05029 - 0.0001537 * T)
    e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
    C = (math.sin(rad(M)) * (1.914602 - T * (0.004817 + 0.000014 * T))
         + math.sin(rad(2 * M)) * (0.019993 - 0.000101 * T)
         + math.sin(rad(3 * M)) * 0.000289)
    omega = 125.04 - 1934.136 * T
    lam = L0 + C - 0.00569 - 0.00478 * math.sin(rad(omega))
    eps0 = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60
    eps = eps0 + 0.00256 * math.cos(rad(omega))
    decl = math.asin(math.sin(rad(eps)) * math.sin(rad(lam)))

    y = math.tan(rad(eps) / 2) ** 2
    eqt = 4 * deg(y * math.sin(2 * rad(L0))
                  - 2 * e * math.sin(rad(M))
                  + 4 * e * y * math.sin(rad(M)) * math.cos(2 * rad(L0))
                  - 0.5 * y * y * math.sin(4 * rad(L0))
                  - 1.25 * e * e * math.sin(2 * rad(M)))

    minutos_utc = t_utc.hour * 60 + t_utc.minute + t_utc.second / 60
    tst = (minutos_utc + eqt + 4 * lon) % 1440
    ha = tst / 4 - 180
    if ha < -180:
        ha += 360

    latr = rad(lat)
    cz = (math.sin(latr) * math.sin(decl)
          + math.cos(latr) * math.cos(decl) * math.cos(rad(ha)))
    cz = max(-1.0, min(1.0, cz))
    elev = 90 - deg(math.acos(cz))
    az = (deg(math.atan2(math.sin(rad(ha)),
                         math.cos(rad(ha)) * math.sin(latr)
                         - math.tan(decl) * math.cos(latr))) + 180) % 360

    # refracción atmosférica (aprox. NOAA)
    if elev > -0.575:
        te = math.tan(rad(elev))
        if elev > 85:
            r = 0
        elif elev > 5:
            r = 58.1 / te - 0.07 / te ** 3 + 0.000086 / te ** 5
        else:
            r = 1735 + elev * (-518.2 + elev * (103.4 + elev * (-12.79 + elev * 0.711)))
        elev += r / 3600
    return az, elev


def vector_sol(az, elev):
    """Vector unitario (coordenadas Blender) que apunta HACIA el sol."""
    a = math.radians(NORTE_GRADOS)
    norte = Vector((math.sin(a), math.cos(a), 0))
    este = Vector((math.cos(a), -math.sin(a), 0))
    azr, elr = math.radians(az), math.radians(elev)
    h = (norte * math.cos(azr) + este * math.sin(azr)) * math.cos(elr)
    return Vector((h.x, h.y, math.sin(elr))).normalized()


def _anio():
    return ANIO or dt.date.today().year


def _fecha(dia, mes):
    anio = _anio()
    ultimo = (dt.date(anio + (mes == 12), mes % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(anio, mes, min(dia, ultimo))


def _hhmm(h):
    hh = int(h)
    mm = int(round((h - hh) * 60))
    if mm == 60:
        hh, mm = hh + 1, 0
    return f"{hh:02d}:{mm:02d}"


# -----------------------------------------------------------------------------
# Utilidades de escena
# -----------------------------------------------------------------------------

def _coleccion(nombre, limpiar=True):
    col = bpy.data.collections.get(nombre)
    if col and limpiar:
        for o in list(col.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
        for c in list(col.children):
            bpy.data.collections.remove(c)
    if not col:
        col = bpy.data.collections.new(nombre)
        bpy.context.scene.collection.children.link(col)
    return col


def _material(nombre, color, rough=0.6, alpha=1.0, emision=None):
    m = bpy.data.materials.get(nombre) or bpy.data.materials.new(nombre)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if alpha < 1.0:
        # vidrio "arquitectónico": deja pasar la luz sin cáusticas
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        tr.inputs["Color"].default_value = (*color[:3], 1)
        gl = nt.nodes.new("ShaderNodeBsdfGlossy")
        gl.inputs["Roughness"].default_value = 0.02
        mix = nt.nodes.new("ShaderNodeMixShader")
        mix.inputs[0].default_value = 1 - alpha
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(gl.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
    else:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (*color[:3], 1)
        bsdf.inputs["Roughness"].default_value = rough
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    m.diffuse_color = (*color[:3], 1)
    return m


def _caja(nombre, col, centro, dims, mat, rot=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(dims), verts=bm.verts)
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(nombre, me)
    ob.location = centro
    if rot is not None:
        ob.rotation_euler = rot
    me.materials.append(mat)
    col.objects.link(ob)
    return ob


def _aplicar_boolean(ob, cortador):
    mod = ob.modifiers.new("corte", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = cortador
    mod.solver = "EXACT"
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    vieja = ob.data
    ob.data = me
    bpy.data.meshes.remove(vieja)


# -----------------------------------------------------------------------------
# Construcción del quincho
# -----------------------------------------------------------------------------

def construir_quincho():
    col = _coleccion(COLECCION)

    m_piso = _material("Q_Piso", (0.62, 0.60, 0.57), 0.8)
    m_pasto = _material("Q_Pasto", (0.10, 0.22, 0.06), 0.9)
    m_muro = _material("Q_Muro", (0.85, 0.84, 0.80), 0.7)
    m_techo = _material("Q_Techo", (0.30, 0.22, 0.15), 0.6)
    m_madera = _material("Q_Madera", (0.40, 0.27, 0.15), 0.6)
    m_vidrio = _material("Q_Vidrio", (0.85, 0.93, 1.0), alpha=0.12)
    m_marco = _material("Q_MarcoVelux", (0.15, 0.15, 0.15), 0.4)

    # terreno y piso
    _caja("Terreno", col, (ANCHO / 2, PROFUNDIDAD / 2, -0.06), (40, 40, 0.1), m_pasto)
    piso = _caja("Piso", col, (ANCHO / 2, PROFUNDIDAD / 2, -0.005),
                 (ANCHO + 0.6, PROFUNDIDAD + 0.6, 0.01), m_piso)
    piso["q_piso"] = True

    # muros
    e = ESPESOR_MURO
    if "fondo" in MUROS:
        _caja("Muro_Casa", col, (ANCHO / 2, -e / 2, ALTURA_MURO_CASA / 2),
              (ANCHO + 4.0, e, ALTURA_MURO_CASA), m_muro)
    for lado in ("izquierda", "derecha"):
        if lado in MUROS:
            x = -e / 2 if lado == "izquierda" else ANCHO + e / 2
            h = (ALTURA_ALTA + ALTURA_BAJA) / 2
            # muro con borde superior siguiendo la pendiente (aprox. caja + corte)
            _caja(f"Muro_{lado}", col, (x, PROFUNDIDAD / 2, h / 2),
                  (e, PROFUNDIDAD, h), m_muro)
    if "frente" in MUROS:
        _caja("Muro_frente", col, (ANCHO / 2, PROFUNDIDAD + e / 2, ALTURA_BAJA / 2),
              (ANCHO, e, ALTURA_BAJA), m_muro)

    # pilares del frente
    xs = PILARES_FRENTE_X or [PILAR_LADO / 2, ANCHO - PILAR_LADO / 2]
    for i, x in enumerate(xs):
        _caja(f"Pilar_{i + 1}", col, (x, PROFUNDIDAD - PILAR_LADO / 2, ALTURA_BAJA / 2),
              (PILAR_LADO, PILAR_LADO, ALTURA_BAJA), m_madera)
    # viga frontal
    _caja("Viga_Frente", col, (ANCHO / 2, PROFUNDIDAD - PILAR_LADO / 2, ALTURA_BAJA - 0.10),
          (ANCHO, PILAR_LADO, 0.20), m_madera)["q_techo"] = True

    # techo inclinado (una agua)
    caida = ALTURA_ALTA - ALTURA_BAJA
    ang = math.atan2(caida, PROFUNDIDAD)          # pendiente
    largo_planta = PROFUNDIDAD + ALERO_FRENTE
    largo_incl = largo_planta / math.cos(ang)
    ancho_t = ANCHO + 2 * ALERO_LADOS
    # punto medio de la cara inferior del techo
    y_mid = largo_planta / 2
    z_mid_inf = ALTURA_ALTA - math.tan(ang) * y_mid
    n = Vector((0, math.sin(ang), math.cos(ang)))   # normal del techo
    centro = Vector((ANCHO / 2, y_mid, z_mid_inf)) + n * (ESPESOR_TECHO / 2)
    rot = (-ang, 0, 0)
    techo = _caja("Techo", col, centro, (ancho_t, largo_incl, ESPESOR_TECHO), m_techo, rot)
    techo["q_techo"] = True

    # ventanas Velux: cortar el techo y poner vidrio + marco
    for i, (xc, d_muro, w, l) in enumerate(VELUX, 1):
        z_inf = ALTURA_ALTA - math.tan(ang) * d_muro
        c = Vector((xc, d_muro, z_inf)) + n * (ESPESOR_TECHO / 2)
        cort = _caja(f"_corte_{i}", col, c, (w, l, ESPESOR_TECHO * 4), m_techo, rot)
        bpy.context.view_layer.update()
        _aplicar_boolean(techo, cort)
        bpy.data.objects.remove(cort, do_unlink=True)

        vid = _caja(f"Velux_{i}_Vidrio", col, c + n * (ESPESOR_TECHO / 2 + 0.03),
                    (w - 0.10, l - 0.10, 0.01), m_vidrio, rot)
        vid["q_vidrio"] = True
        vid.visible_shadow = False   # deja pasar el sol
        # marco (4 piezas)
        t = 0.06
        eje_x = Vector((1, 0, 0))
        eje_l = Vector((0, math.cos(ang), -math.sin(ang)))
        base = c + n * (ESPESOR_TECHO / 2 + 0.03)
        for j, (off, dims) in enumerate([
            (eje_l * (l / 2 - t / 2), (w, t, 0.08)),
            (-eje_l * (l / 2 - t / 2), (w, t, 0.08)),
            (eje_x * (w / 2 - t / 2), (t, l, 0.08)),
            (-eje_x * (w / 2 - t / 2), (t, l, 0.08)),
        ]):
            mk = _caja(f"Velux_{i}_Marco{j}", col, base + off, dims, m_marco, rot)
            mk["q_techo"] = True

    _crear_camaras(col)
    _crear_brujula(col)
    return col


def _crear_camaras(col):
    # Planta (cenital ortográfica) - el techo se oculta para la cámara pero sigue haciendo sombra
    cd = bpy.data.cameras.new("Cam_Planta")
    cd.type = "ORTHO"
    cd.ortho_scale = max(ANCHO, PROFUNDIDAD) * 1.6
    c = bpy.data.objects.new("Cam_Planta", cd)
    c.location = (ANCHO / 2, PROFUNDIDAD / 2, 20)
    col.objects.link(c)

    # Interior: desde la esquina frontal izquierda mirando hacia el fondo
    cd = bpy.data.cameras.new("Cam_Interior")
    cd.lens = 16
    c = bpy.data.objects.new("Cam_Interior", cd)
    c.location = (0.35, PROFUNDIDAD + 0.6, 1.65)
    _apuntar(c, Vector((ANCHO * 0.65, PROFUNDIDAD * 0.30, 0.4)))
    col.objects.link(c)

    # Exterior
    cd = bpy.data.cameras.new("Cam_Exterior")
    cd.lens = 24
    c = bpy.data.objects.new("Cam_Exterior", cd)
    c.location = (ANCHO + 5.5, PROFUNDIDAD + 7.5, 5.5)
    _apuntar(c, Vector((ANCHO / 2, PROFUNDIDAD / 2, 1.8)))
    col.objects.link(c)
    bpy.context.scene.camera = c


def _apuntar(obj, objetivo):
    d = objetivo - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def _crear_brujula(col):
    """Flecha N en el suelo, para verificar la orientación."""
    a = math.radians(NORTE_GRADOS)
    norte = Vector((math.sin(a), math.cos(a), 0))
    p0 = Vector((ANCHO + 1.5, PROFUNDIDAD / 2, 0.01))
    m = _material("Q_Brujula", (0.8, 0.05, 0.05), 0.5)
    largo = 1.2
    flecha = _caja("Brujula_Norte", col, p0 + norte * largo / 2, (0.08, largo, 0.02), m,
                   (0, 0, -a))
    flecha.hide_select = True
    txt = bpy.data.curves.new("N", "FONT")
    txt.body = "N"
    txt.size = 0.5
    txt.align_x = "CENTER"
    t = bpy.data.objects.new("Brujula_N", txt)
    t.location = p0 + norte * (largo + 0.35)
    t.rotation_euler = (0, 0, -a)
    t.data.materials.append(m)
    col.objects.link(t)


# -----------------------------------------------------------------------------
# Plano de referencia
# -----------------------------------------------------------------------------

def importar_plano(ruta=None, ancho_real=None, pos=None, rot_grados=None):
    ruta = ruta or PLANO_IMAGEN
    if not ruta or not os.path.exists(ruta):
        return None
    ancho_real = ancho_real or PLANO_ANCHO_REAL
    pos = pos or PLANO_POSICION
    rot_grados = PLANO_ROTACION if rot_grados is None else rot_grados

    col = _coleccion("Planos", limpiar=False)
    img = bpy.data.images.load(ruta, check_existing=True)
    w, h = img.size
    alto_real = ancho_real * h / max(w, 1)
    nombre = "Plano_" + os.path.splitext(os.path.basename(ruta))[0]
    if nombre in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[nombre], do_unlink=True)

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    uv = bm.loops.layers.uv.new()
    for f in bm.faces:
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x + 0.5, lp.vert.co.y + 0.5)
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(nombre, me)
    ob.scale = (ancho_real, alto_real, 1)
    ob.location = (pos[0], pos[1], 0.003)
    ob.rotation_euler = (0, 0, math.radians(rot_grados))

    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    em = nt.nodes.new("ShaderNodeEmission")
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    me.materials.append(mat)
    ob.visible_shadow = False
    col.objects.link(ob)
    return ob


# -----------------------------------------------------------------------------
# Sol, cielo y render
# -----------------------------------------------------------------------------

def _sol_obj():
    sol = bpy.data.objects.get("Sol")
    if not sol:
        ld = bpy.data.lights.new("Sol", "SUN")
        sol = bpy.data.objects.new("Sol", ld)
        bpy.context.scene.collection.objects.link(sol)
    sol.data.energy = 4.0
    sol.data.angle = math.radians(0.53)   # tamaño aparente real del sol
    return sol


def _configurar_mundo():
    sc = bpy.context.scene
    w = sc.world or bpy.data.worlds.new("Mundo")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.name = "Fondo"
    nt.links.new(bg.outputs[0], out.inputs[0])
    bg.inputs["Color"].default_value = (0.45, 0.62, 0.90, 1)
    bg.inputs["Strength"].default_value = 0.6

    # motor y color
    sc.render.engine = "CYCLES"
    sc.cycles.samples = MUESTRAS_CYCLES
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = RESOLUCION
    try:
        sc.view_settings.view_transform = "AgX"
    except TypeError:
        sc.view_settings.view_transform = "Filmic"
    sc.view_settings.exposure = -0.3


def aplicar_sol(dia, mes, hora):
    """Coloca el sol para la fecha/hora local de Chile. Devuelve (az, elev)."""
    fecha = _fecha(dia, mes)
    az, el = posicion_sol(LATITUD, LONGITUD, fecha, hora)
    sol = _sol_obj()
    v = vector_sol(az, el)
    sol.rotation_euler = v.to_track_quat("Z", "Y").to_euler()
    sol.location = Vector((ANCHO / 2, PROFUNDIDAD / 2, 0)) + v * 8
    noche = el <= 0
    sol.data.energy = 0.0 if noche else 4.0 * min(1.0, 0.25 + el / 25)
    sol.hide_render = noche
    w = bpy.context.scene.world
    if w and w.node_tree and "Fondo" in w.node_tree.nodes:
        fondo = w.node_tree.nodes["Fondo"]
        k = max(0.03, min(1.0, (el + 4) / 30))
        fondo.inputs["Strength"].default_value = 0.6 * k
        calido = max(0.0, 1 - el / 15) if el > 0 else 0.3
        fondo.inputs["Color"].default_value = (0.45 + 0.35 * calido, 0.62 + 0.05 * calido,
                                               0.90 - 0.40 * calido, 1)
    return az, el


# -----------------------------------------------------------------------------
# Análisis: mapa de horas de sol en el piso
# -----------------------------------------------------------------------------

def _rayo_libre(sc, dg, origen, d):
    """True si el rayo llega al cielo. Segundo valor: pasó por un Velux."""
    o = origen.copy()
    por_vidrio = False
    for _ in range(12):
        hit, loc, _n, _i, ob, _m = sc.ray_cast(dg, o, d)
        if not hit:
            return True, por_vidrio
        orig = ob.original if hasattr(ob, "original") else ob
        if orig.get("q_vidrio") or orig.name.startswith("Brujula") \
                or orig.name.startswith("Mapa_") or orig.name.startswith("Plano_"):
            por_vidrio = por_vidrio or bool(orig.get("q_vidrio"))
            o = loc + d * 1e-3
            continue
        return False, por_vidrio
    return False, por_vidrio


def mapa_horas_sol(dia, mes, paso_m=None, paso_min=None, csv_ruta=None):
    """Calcula horas de sol directo en cada punto del piso bajo el techo.
    Crea el objeto 'Mapa_Horas_Sol' coloreado y devuelve un resumen."""
    paso_m = paso_m or PASO_MAPA_M
    paso_min = paso_min or PASO_MAPA_MIN
    sc = bpy.context.scene
    fecha = _fecha(dia, mes)

    # ocultar mapas anteriores para que no estorben
    for o in list(bpy.data.objects):
        if o.name.startswith("Mapa_"):
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()

    nx = max(1, int(round(ANCHO / paso_m)))
    ny = max(1, int(round(PROFUNDIDAD / paso_m)))
    dx, dy = ANCHO / nx, PROFUNDIDAD / ny
    puntos = [Vector(((i + 0.5) * dx, (j + 0.5) * dy, 0.02))
              for j in range(ny) for i in range(nx)]
    horas = [0.0] * len(puntos)
    horas_velux = [0.0] * len(puntos)
    filas = []
    h_paso = paso_min / 60.0
    t = 5.0
    area_celda = dx * dy
    while t <= 21.5:
        az, el = posicion_sol(LATITUD, LONGITUD, fecha, t)
        area_sol = area_vel = 0.0
        if el > 0.5:
            d = vector_sol(az, el)
            for k, p in enumerate(puntos):
                libre, por_vid = _rayo_libre(sc, dg, p, d)
                if libre:
                    horas[k] += h_paso
                    area_sol += area_celda
                    if por_vid:
                        horas_velux[k] += h_paso
                        area_vel += area_celda
        filas.append((_hhmm(t), round(az, 1), round(el, 1),
                      round(area_sol, 2), round(area_vel, 2)))
        t += h_paso

    _crear_mapa(nx, ny, dx, dy, horas)

    if csv_ruta:
        os.makedirs(os.path.dirname(csv_ruta) or ".", exist_ok=True)
        with open(csv_ruta, "w", newline="", encoding="utf-8-sig") as f:
            wr = csv.writer(f, delimiter=";")
            wr.writerow([f"Fecha {fecha.isoformat()}  lat {LATITUD} lon {LONGITUD}  "
                         f"UTC{offset_chile(fecha):+d}"])
            wr.writerow(["hora", "azimut_sol", "elevacion_sol",
                         "m2_piso_con_sol", "m2_con_sol_por_velux"])
            for fila in filas:
                if fila[2] > 0:
                    wr.writerow([fila[0]] + [str(x).replace(".", ",") for x in fila[1:]])

    total = ANCHO * PROFUNDIDAD
    return {
        "fecha": fecha.isoformat(),
        "max_horas": round(max(horas), 2),
        "promedio_horas": round(sum(horas) / len(horas), 2),
        "pct_piso_con_algo_de_sol": round(100 * sum(1 for h in horas if h > 0) / len(horas), 1),
        "m2_max_sol_por_velux": round(max((r[4] for r in filas), default=0), 2),
        "hora_max_sol_por_velux": (max(filas, key=lambda r: r[4])[0]
                                   if filas and max(r[4] for r in filas) > 0 else "—"),
        "area_piso_m2": total,
    }


def _color_escala(f):
    """0 = azul oscuro, 1 = amarillo/blanco (escala tipo 'inferno' simplificada)."""
    stops = [(0.0, (0.05, 0.05, 0.25)), (0.25, (0.35, 0.05, 0.50)),
             (0.5, (0.80, 0.15, 0.25)), (0.75, (0.98, 0.55, 0.05)),
             (1.0, (1.0, 0.95, 0.55))]
    f = max(0.0, min(1.0, f))
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if f <= b:
            u = (f - a) / (b - a)
            return tuple(ca[i] + (cb[i] - ca[i]) * u for i in range(3))
    return stops[-1][1]


def _crear_mapa(nx, ny, dx, dy, horas, escala_max=None):
    col = bpy.data.collections.get(COLECCION) or _coleccion(COLECCION, False)
    hmax = escala_max or max(1.0, math.ceil(max(horas)))
    me = bpy.data.meshes.new("Mapa_Horas_Sol")
    verts, caras = [], []
    for j in range(ny):
        for i in range(nx):
            x0, y0 = i * dx, j * dy
            b = len(verts)
            verts += [(x0, y0, 0.006), (x0 + dx, y0, 0.006),
                      (x0 + dx, y0 + dy, 0.006), (x0, y0 + dy, 0.006)]
            caras.append((b, b + 1, b + 2, b + 3))
    me.from_pydata(verts, [], caras)
    attr = me.color_attributes.new("horas", "FLOAT_COLOR", "CORNER")
    for k, poly in enumerate(me.polygons):
        c = _color_escala(horas[k] / hmax)
        for li in poly.loop_indices:
            attr.data[li].color = (*c, 1)
    ob = bpy.data.objects.new("Mapa_Horas_Sol", me)
    ob.visible_shadow = False
    mat = bpy.data.materials.new("Q_Mapa")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    a = nt.nodes.new("ShaderNodeVertexColor")
    a.layer_name = "horas"
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(a.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    me.materials.append(mat)
    col.objects.link(ob)

    # leyenda
    for k in range(int(hmax) + 1):
        c = _color_escala(k / hmax)
        m = bpy.data.materials.new(f"Q_Ley{k}")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.remove(nt.nodes["Principled BSDF"])
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*c, 1)
        nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
        x = k * (ANCHO / (hmax + 1))
        sw = _caja(f"Mapa_Ley_{k}", col, (x + 0.15, -0.55, 0.01), (0.3, 0.25, 0.01), m)
        sw.visible_shadow = False
        tc = bpy.data.curves.new(f"Mapa_LeyT_{k}", "FONT")
        tc.body = f"{k}h"
        tc.size = 0.22
        t = bpy.data.objects.new(f"Mapa_LeyT_{k}", tc)
        t.location = (x + 0.35, -0.65, 0.01)
        t.data.materials.append(m)
        t.visible_shadow = False
        col.objects.link(t)
    return ob


# -----------------------------------------------------------------------------
# Renders automáticos
# -----------------------------------------------------------------------------

def _techo_visible_camara(visible):
    for o in bpy.data.collections[COLECCION].all_objects:
        if o.get("q_techo") or o.name.startswith("Velux_") or o.name == "Muro_Casa":
            o.visible_camera = visible


def _mostrar_mapa(visible):
    for o in bpy.data.objects:
        if o.name.startswith("Mapa_"):
            o.hide_render = not visible


def render(ruta, camara="Cam_Interior"):
    sc = bpy.context.scene
    sc.camera = bpy.data.objects[camara]
    planta = camara == "Cam_Planta"
    _techo_visible_camara(not planta)
    sc.render.resolution_x, sc.render.resolution_y = RESOLUCION
    if planta:
        sc.render.resolution_y = int(RESOLUCION[0] * 0.75)
    sc.render.filepath = ruta
    bpy.ops.render.render(write_still=True)
    _techo_visible_camara(True)


def estudio_completo(salida, fechas=None, horas=None, camaras=("Cam_Planta", "Cam_Interior")):
    fechas = fechas or FECHAS_ESTUDIO
    horas = horas or HORAS_ESTUDIO
    os.makedirs(salida, exist_ok=True)
    resumen = []
    for dia, mes, nombre in fechas:
        etiqueta = f"{mes:02d}-{dia:02d}"
        # mapa de horas de sol
        r = mapa_horas_sol(dia, mes, csv_ruta=os.path.join(salida, f"sol_{etiqueta}.csv"))
        r["nombre"] = nombre
        resumen.append(r)
        aplicar_sol(dia, mes, 13)
        bpy.context.scene.world.node_tree.nodes["Fondo"].inputs["Strength"].default_value = 0.6
        _mostrar_mapa(True)
        render(os.path.join(salida, f"mapa_horas_sol_{etiqueta}.png"), "Cam_Planta")
        _mostrar_mapa(False)
        for h in horas:
            az, el = aplicar_sol(dia, mes, h)
            if el <= 0:
                continue
            for cam in camaras:
                tipo = "planta" if cam == "Cam_Planta" else (
                    "interior" if cam == "Cam_Interior" else "exterior")
                render(os.path.join(salida, f"{etiqueta}_{int(h):02d}h_{tipo}.png"), cam)
            print(f"  {nombre} {_hhmm(h)}  azimut {az:6.1f}°  elevación {el:5.1f}°")
    with open(os.path.join(salida, "resumen.txt"), "w", encoding="utf-8") as f:
        for r in resumen:
            linea = (f"{r['nombre']} ({r['fecha']}): máx {r['max_horas']} h de sol en un punto, "
                     f"promedio {r['promedio_horas']} h, {r['pct_piso_con_algo_de_sol']}% del piso "
                     f"recibe algo de sol; mayor mancha de sol por Velux "
                     f"{r['m2_max_sol_por_velux']} m² a las {r['hora_max_sol_por_velux']}.")
            f.write(linea + "\n")
            print(linea)
    _mostrar_mapa(True)
    return resumen


# -----------------------------------------------------------------------------
# Animación de un día completo (timeline)
# -----------------------------------------------------------------------------
# 1 frame = 5 minutos, desde las 06:00. Frame 1 = 06:00 ; frame 181 = 21:00

MIN_POR_FRAME = 5
HORA_INICIO_ANIM = 6.0


def _al_cambiar_frame(scene, *args):
    if not getattr(scene, "qs_animar", False):
        return
    hora = HORA_INICIO_ANIM + (scene.frame_current - 1) * MIN_POR_FRAME / 60.0
    scene["qs_hora_anim"] = hora
    aplicar_sol(scene.qs_dia, scene.qs_mes, hora)


def configurar_animacion():
    sc = bpy.context.scene
    sc.frame_start = 1
    sc.frame_end = int((21.0 - HORA_INICIO_ANIM) * 60 / MIN_POR_FRAME) + 1
    sc.render.fps = 12
    for h in list(bpy.app.handlers.frame_change_post):
        if getattr(h, "__name__", "") == "_al_cambiar_frame":
            bpy.app.handlers.frame_change_post.remove(h)
    bpy.app.handlers.frame_change_post.append(_al_cambiar_frame)


# -----------------------------------------------------------------------------
# Interfaz: panel "Quincho Sol" en la barra lateral (tecla N)
# -----------------------------------------------------------------------------

def _actualizar(self, context):
    aplicar_sol(self.qs_dia, self.qs_mes, self.qs_hora)


class QS_OT_mapa(bpy.types.Operator):
    bl_idname = "quincho.mapa_sol"
    bl_label = "Calcular mapa de horas de sol"
    bl_description = "Calcula cuántas horas de sol directo recibe cada punto del piso en el día elegido"

    def execute(self, context):
        sc = context.scene
        ruta = bpy.path.abspath("//") or os.path.expanduser("~")
        r = mapa_horas_sol(sc.qs_dia, sc.qs_mes,
                           csv_ruta=os.path.join(ruta, f"sol_{sc.qs_mes:02d}-{sc.qs_dia:02d}.csv"))
        aplicar_sol(sc.qs_dia, sc.qs_mes, sc.qs_hora)
        self.report({"INFO"}, f"Máx {r['max_horas']} h | {r['pct_piso_con_algo_de_sol']}% del piso "
                              f"con sol | mayor mancha por Velux {r['m2_max_sol_por_velux']} m² "
                              f"a las {r['hora_max_sol_por_velux']}")
        return {"FINISHED"}


class QS_OT_borrar_mapa(bpy.types.Operator):
    bl_idname = "quincho.borrar_mapa"
    bl_label = "Borrar mapa"

    def execute(self, context):
        for o in list(bpy.data.objects):
            if o.name.startswith("Mapa_"):
                bpy.data.objects.remove(o, do_unlink=True)
        return {"FINISHED"}


class QS_OT_reconstruir(bpy.types.Operator):
    bl_idname = "quincho.reconstruir"
    bl_label = "Reconstruir quincho"
    bl_description = "Vuelve a crear el quincho con los valores de la CONFIGURACIÓN del script"

    def execute(self, context):
        construir_quincho()
        sc = context.scene
        aplicar_sol(sc.qs_dia, sc.qs_mes, sc.qs_hora)
        return {"FINISHED"}


class QS_OT_estudio(bpy.types.Operator):
    bl_idname = "quincho.estudio"
    bl_label = "Generar estudio completo (renders)"
    bl_description = "Renderiza solsticios/equinoccio a varias horas. Puede tardar varios minutos"

    def execute(self, context):
        base = bpy.path.abspath("//") or os.path.expanduser("~")
        salida = os.path.join(base, "estudio_sol")
        estudio_completo(salida)
        self.report({"INFO"}, f"Listo: {salida}")
        return {"FINISHED"}


class QS_PT_panel(bpy.types.Panel):
    bl_label = "Quincho Sol"
    bl_idname = "QS_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Quincho Sol"

    def draw(self, context):
        sc = context.scene
        L = self.layout
        col = L.column(align=True)
        col.prop(sc, "qs_dia")
        col.prop(sc, "qs_mes")
        col.prop(sc, "qs_hora", slider=True)
        fecha = _fecha(sc.qs_dia, sc.qs_mes)
        az, el = posicion_sol(LATITUD, LONGITUD, fecha, sc.qs_hora)
        box = L.box()
        box.label(text=f"{fecha.strftime('%d/%m/%Y')}  {_hhmm(sc.qs_hora)}  (UTC{offset_chile(fecha):+d})")
        box.label(text=f"Azimut {az:.1f}°   Elevación {el:.1f}°")
        if el <= 0:
            box.label(text="Sol bajo el horizonte", icon="ERROR")
        L.separator()
        L.prop(sc, "qs_animar", text="Animar día en la línea de tiempo")
        if sc.qs_animar:
            L.label(text="Barra espaciadora = play (1 frame = 5 min)")
        L.separator()
        L.operator("quincho.mapa_sol", icon="LIGHT_SUN")
        L.operator("quincho.borrar_mapa", icon="TRASH")
        L.separator()
        L.operator("quincho.reconstruir", icon="FILE_REFRESH")
        L.operator("quincho.estudio", icon="RENDER_STILL")
        L.label(text=f"Lat {LATITUD:.4f}  Lon {LONGITUD:.4f}  Norte {NORTE_GRADOS:.0f}°")


_CLASES = (QS_OT_mapa, QS_OT_borrar_mapa, QS_OT_reconstruir, QS_OT_estudio, QS_PT_panel)


def registrar():
    S = bpy.types.Scene
    S.qs_dia = bpy.props.IntProperty(name="Día", min=1, max=31,
                                     default=FECHA_INICIAL[0], update=_actualizar)
    S.qs_mes = bpy.props.IntProperty(name="Mes", min=1, max=12,
                                     default=FECHA_INICIAL[1], update=_actualizar)
    S.qs_hora = bpy.props.FloatProperty(name="Hora", min=5.0, max=21.5, step=25,
                                        default=HORA_INICIAL, precision=2, update=_actualizar)
    S.qs_animar = bpy.props.BoolProperty(name="Animar", default=False)
    for c in _CLASES:
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass
        bpy.utils.register_class(c)


# -----------------------------------------------------------------------------
# Programa principal
# -----------------------------------------------------------------------------

def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    construir_quincho()
    importar_plano()
    _configurar_mundo()
    registrar()
    configurar_animacion()
    sc = bpy.context.scene
    aplicar_sol(*FECHA_INICIAL, HORA_INICIAL)

    if "--estudio" in argv:
        salida = argv[argv.index("--salida") + 1] if "--salida" in argv else \
            os.path.join(os.getcwd(), "estudio_sol")
        estudio_completo(salida)
        if "--guardar" in argv:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(salida, "quincho_sol.blend"))
    else:
        print("Quincho Sol listo. Abre la barra lateral con la tecla N > pestaña 'Quincho Sol'.")


if __name__ == "__main__":
    main()
