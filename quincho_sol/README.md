# Quincho Sol: simulación del sol bajo el techo del quincho con ventanas Velux

Script para **Blender** que modela el quincho con su techo de una agua y sus
ventanas Velux, y simula por dónde entra el sol en cualquier fecha y hora,
calculando la posición real del sol para tu ubicación en Chile.

![Exterior](ejemplos/12-21_15h_exterior.jpg)

---

## 1. Instalar Blender en tu computador (Windows 11)

**Opción A: página oficial (recomendada)**
1. Entra a <https://www.blender.org/download/>.
2. Descarga **Blender 4.5 LTS** (versión de soporte largo) o la última 5.x.
   Las dos sirven.
3. Ejecuta el instalador `.msi` y deja todo por defecto.

**Opción B: terminal (PowerShell)**
```powershell
winget install --id BlenderFoundation.Blender -e
```

**Ajustes para tu ASUS Zenbook Duo (Intel Arc):**
- En Blender: `Edit > Preferences > System > Cycles Render Devices`. Si
  aparece **oneAPI** con tu Intel Arc Graphics, actívalo para renderizar más
  rápido. Si no aparece, el CPU (Core Ultra 9) funciona bien. Un estudio
  completo tarda entre 5 y 15 minutos.
- Por el dock DisplayLink la vista 3D puede andar más lenta. Si pasa, mueve la
  ventana de Blender a la pantalla del notebook.

---

## 2. Ejecutar la simulación

1. Abre Blender y elige **General**.
2. Ve a la pestaña **Scripting** (arriba a la derecha).
3. En el editor de texto: **Open** (o `Alt+O`) y elige `quincho_sol.py`.
4. Presiona **▶ Run Script** (o `Alt+P`).
5. Vuelve a la pestaña **Layout**, pon el mouse sobre la vista 3D y presiona
   **N**. Aparece la pestaña **Quincho Sol**.
6. Para ver las sombras en vivo, cambia la vista a **Rendered** (`Z` > Rendered,
   o el último circulito arriba a la derecha de la vista 3D).

### El panel "Quincho Sol"

| Control | Qué hace |
|---|---|
| Día / Mes / Hora | Mueve el sol. La sombra se actualiza al tiro. Muestra azimut, elevación y si es horario de verano o invierno (UTC-3 / UTC-4). |
| Animar día en la línea de tiempo | Con la barra espaciadora el sol recorre el día de 06:00 a 21:00 (1 frame = 5 min). |
| Calcular mapa de horas de sol | Pinta el piso con cuántas horas de sol directo recibe cada punto ese día y guarda un CSV hora a hora. |
| Reconstruir quincho | Vuelve a armar el modelo después de cambiar medidas en el script. |
| Generar estudio completo | Renderiza solsticios y equinoccio a las 9, 11, 13, 15, 17 y 19 h (planta e interior), más los mapas y un resumen. Guarda el `.blend` antes de usarlo; el estudio queda en la carpeta `estudio_sol`, al lado del archivo. |

**Cámaras:** `Cam_Exterior`, `Cam_Interior` y `Cam_Planta`. Para mirar por una,
selecciónala en el Outliner y presiona `Ctrl + Numpad 0`. En la vista de planta
el techo se oculta, pero su sombra sigue apareciendo.

### Sin abrir la interfaz (por consola)
```powershell
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" -b -P quincho_sol.py -- --estudio --salida C:\quincho\estudio --guardar
```

---

## 3. Poner los datos reales de tu quincho

Abre `quincho_sol.py` (con el Bloc de notas o en el mismo Blender) y edita la
sección **CONFIGURACIÓN** de arriba. Todo va en metros.

| Parámetro | Qué es | De dónde sacarlo |
|---|---|---|
| `LATITUD`, `LONGITUD` | Ubicación exacta | Google Maps: clic derecho sobre el quincho; el primer valor es la latitud (ej. `-33.35…`) y el segundo la longitud (`-70.5…`). |
| `NORTE_GRADOS` | Hacia dónde está el norte respecto del frente del quincho | Flecha de norte del plano (ver abajo). |
| `ANCHO`, `PROFUNDIDAD` | Planta del quincho | Planta de arquitectura. |
| `ALTURA_ALTA`, `ALTURA_BAJA` | Altura interior del techo en el muro y en el frente | Elevaciones o cortes. |
| `ALERO_FRENTE`, `ALERO_LADOS` | Aleros | Planta de techo. |
| `VELUX` | Una línea por ventana: posición y medidas | Planta de techo; medidas del modelo Velux (MK08 = 78×140 cm, etc.). |
| `MUROS` | Qué lados están cerrados | Planta. |

**Cómo fijar el norte:** el modelo pone el muro de la casa abajo (lado `Y = 0`)
y el frente abierto arriba. Imagina el plano rotado para que quede así y mira
hacia dónde apunta la flecha de norte, en grados en sentido horario desde
"arriba":
- Arriba → `0` (el quincho abre al norte, lo ideal en Chile)
- Derecha → `90`
- Abajo → `180`
- Izquierda → `270`
- También sirven valores intermedios, como `35`.

Para comprobarlo, en el modelo hay una flecha roja con una **N** en el suelo.

**Ventanas Velux:** cada línea es `(x_centro, distancia_desde_muro, ancho, largo)`.
```python
VELUX = [
    (1.50, 1.80, 0.78, 1.40),   # MK08 a 1,5 m del borde izquierdo y a 1,8 m del muro
    (3.00, 1.80, 0.78, 1.40),
]
```

---

## 4. Calcar tus planos (opcional)

### Como imagen (lo más fácil)
1. Exporta la planta a PNG o JPG (desde el PDF, una captura o Google Maps
   satelital).
2. En el script:
   ```python
   PLANO_IMAGEN = r"C:\Users\...\planta.png"
   PLANO_ANCHO_REAL = 20.0   # cuántos metros mide de ancho la imagen completa
   ```
3. Ejecuta el script otra vez. La imagen queda en el suelo, en la colección
   `Planos`, y puedes moverla o rotarla (`G`, `R`) hasta que calce con el quincho.

### Si el arquitecto te da DWG/DXF
- Pídele un **DXF**. En Blender: `File > Import` (si no aparece DXF, actívalo
  en `Edit > Preferences > Add-ons/Extensions` buscando "DXF").
- Las elevaciones sirven para verificar alturas. Ponlas como imagen igual que
  arriba y rótalas 90° en X.

> Si me pasas los planos (PDF o imágenes), las medidas de las elevaciones y la
> ubicación, ajusto yo la CONFIGURACIÓN y te devuelvo el script listo.

---

## 5. Cómo leer los resultados

- **Mapa de horas de sol** (`mapa_horas_sol_MM-DD.png`): el azul oscuro no
  recibe sol directo y el amarillo claro recibe el máximo. La leyenda va abajo,
  en horas.
- **CSV** (`sol_MM-DD.csv`, se abre en Excel): para cada 10 minutos da el azimut
  y la elevación del sol, los m² de piso con sol y cuántos de esos m² entran
  **por los Velux** (separado del sol que entra por los costados abiertos).
- **`resumen.txt`**: una línea por fecha.

### Lo que muestra el ejemplo incluido (quincho genérico 6×4 m, 3 Velux MK08, abierto al norte)

| Fecha | Mancha máxima por Velux | Comentario |
|---|---|---|
| 21 dic (verano) | 3,1 m² cerca de las 13:30 | El sol está casi vertical (80°) y los Velux proyectan manchas casi debajo de ellos. |
| 21 mar (equinoccio) | 1,3 m² cerca de las 13:30 | Las manchas se corren hacia el muro de la casa. |
| 21 jun (invierno) | 0 m² en el piso | Con el sol a 33° como máximo, la luz de los Velux cae en el muro de la casa y no en el piso. El sol de invierno entra directo por el frente abierto. |

Son valores del modelo genérico. Con tus medidas reales van a cambiar.

![Mapa verano](ejemplos/mapa_horas_sol_12-21.jpg)
![Lámina verano](ejemplos/lamina_12-21_interior.jpg)
![Lámina invierno](ejemplos/lamina_06-21_planta.jpg)

---

## Notas técnicas
- Posición solar: algoritmo NOAA con refracción atmosférica. Comparado con
  Santiago, da mediodía solar el 21/12 a las 13:40 con 80° de elevación y
  puesta de sol a las 20:51.
- Hora de Chile continental automática: UTC-3 desde el primer domingo de
  septiembre hasta el primer domingo de abril, y UTC-4 el resto del año. Si
  cambia la ley, usa `UTC_OFFSET_FORZADO`.
- El vidrio Velux se modela transparente a la luz directa. No considera
  persianas ni toldos.
- Probado en Blender 4.5 LTS y 5.3.
