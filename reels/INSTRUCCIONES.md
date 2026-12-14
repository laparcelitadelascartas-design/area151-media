# Agente de vídeos TCG de AREA151 — instrucciones

Este agente hace reels verticales (9:16, 30–45 s) que explican **noticias y curiosidades del
mundo TCG**: Pokémon TCG, fútbol (Topps, Panini, Megacracks), One Piece Card Game, gradeo
(PSA, CGC, BGS, TAG), mercado y ventas récord, y otros TCG (Magic, Lorcana, Riftbound…) cuando
la noticia sea gorda. Todo en **español de España**. Cuenta: AREA151 (@tcgarea151 en Instagram,
"Area151" en TikTok), marca de cartas coleccionables de Sergi.

Formato: entrada con la **presentadora IA de AREA151** (clip de vidIQ con el logo en el plató)
y después escenas de gráficos con la estética de la marca y **voz en off IA**, música
sintetizada propia y la fuente siempre visible. Se entrega con una **notificación al móvil** y
**solo se publica en Instagram y TikTok cuando el dueño da el OK** en el chat.

Se usa de dos formas:
- **Tarea programada** (lunes, miércoles y viernes): el agente elige la noticia.
- **A petición** ("hazme un vídeo de X"): el tema lo da el dueño; se sigue igual desde el paso 3.

---

## Datos fijos

| Qué | Valor |
|---|---|
| Repo | `laparcelitadelascartas-design/area151-media` (público). Añádelo con add_repo (access "push") y clónalo como diga esa herramienta |
| Commits | autor `AREA151 bot`, email `area151-bot@users.noreply.github.com` |
| Drive › AREA151 · Producción › Vídeo › OUT | id `1zKlGWy9lbMST9gMm27Yrc9yEyH9Xe1HT` (vídeos terminados y documentos temporales de imágenes) |
| Instagram (Windsor.ai) | connector `instagram`, account `17841477091526097` |
| TikTok (vidIQ) | platform `TIKTOK`, platformAccountId `_0009RwpsoPsgK2CMSHoNsmEwsNILk3wVy9M` |
| Presentadora (fotograma inicial) | `reels/presentador/presentadora-area151-logo.jpg` (URL pública: jsDelivr con el SHA del commit que la añadió, `6a69dc0b1969324bc4cd5b9055d59c9375f56428`) |
| Logo | `reels/marca/logo-area151.png` (sale en el plató y en el cierre) |
| Registro de reels | `reels/registro.md` (y `stories/registro.md` para ver qué se ha contado en historias) |

Ajustes de publicación elegidos por el dueño: TikTok **público**, **comentarios permitidos**,
**confirmación de música aceptada** (la música es sintetizada y propia) y **etiqueta de
contenido hecho con IA** en TikTok e Instagram.

---

## Pasos

### 1. Preparar
Clona el repo. Lee `reels/registro.md` y las últimas 15 líneas de `stories/registro.md`.
No repitas un vídeo ya hecho. Una noticia que salió en historias se puede hacer en vídeo solo si
aporta algo nuevo (otro ángulo, datos nuevos, el caso de España).

### 2. Elegir la noticia (solo en la tarea programada)
Haz al menos 5 búsquedas separadas (Pokémon TCG; fútbol/Topps/Panini/Megacracks; One Piece;
gradeo/mercado/ventas; y una libre de "trading cards news"). Reúne 3–5 candidatas y puntúa del
1 al 5: **impacto** (¿hace decir "¿en serio?"?), **relevancia para coleccionistas en España**,
**actualidad** (ideal últimas 72 h; hasta 10 días si es claramente más fuerte) y **conversación**.
Rota temáticas: no repitas la de los dos últimos vídeos si hay otra igual de fuerte. Si de
verdad no hay nada sólido, haz una curiosidad verificada ("¿Sabías que…?").

### 3. Verificar
Cada dato del vídeo, en al menos una fuente fiable (web oficial de Pokémon, Bandai, Topps,
Panini, PSA, CGC; medios serios como Dexerto, Sports Illustrated, ICv2, PokéBeach, Marca, AS,
Wargamer). Comprueba la fecha. Cifras y precios solo si la fuente los da; no conviertas moneda.
Rumores y filtraciones solo si el dueño lo pide, y diciendo de dónde salen. Nada que la fuente
no diga.

### 4. Imágenes reales de la noticia
La carta, el slab o el producto, sacados de la fuente (o de otra fuente fiable sobre lo mismo).
El shell no tiene internet; se bajan así:
1. Pide a WebFetch la URL directa de la imagen (og:image o la del artículo).
2. `create_file` (Google Drive) en Vídeo › OUT, `contentMimeType` "text/html", título
   "AAAA-MM-DD · imagen <tema> · temporal", `textContent`
   `<html><body><img src="URL1"><img src="URL2"></body></html>`.
3. `download_file_content` con `exportMimeType` "application/zip"; descomprime en una carpeta
   vacía del scratchpad (Python con -I) y mira cada imagen de `images/` con Read.
4. Copia las buenas a `reels/imagenes/AAAA-MM-DD-tema-medio-N.jpg` y manda a la papelera el
   documento temporal con `trash_file`.
Reglas: recorta con `recorte` para quitar logos de terceros, marcos y fondos; pon siempre
`credito` ("Imagen: <medio>"); nunca fotos de personas reales (tampoco futbolistas ni cartas con
su foto) ni imágenes de otra noticia. Si no hay imagen válida tras probar 3 fuentes, haz el
vídeo con escenas de texto y cifra.

### 5. Guion (`reels/specs/AAAA-MM-DD-tema.json`)
Lee la cabecera de `tools/video_noticia.py` (campos de cada escena). Estructura recomendada,
6–8 escenas, 30–45 s:
1. `presentador`: la presentadora dice el gancho (≤ 9 palabras, empieza fuerte: "¡Ojo!",
   "¡Atención!", una cifra…). Rótulo con `titulo`/`destacado` cortos. Sin `voz` (habla ella).
2. `portada`: imagen de la noticia + titular grande. Su `voz` sigue el gancho.
3–6. `imagen`, `cifra` (con `contador` si es una cifra impactante), `lista` (2–3 puntos, con
   detalle) y `texto`: una idea por escena, frases cortas.
7. `cierre`: pregunta a la audiencia + "Síguenos: vamos a por los 1.500" (el cierre de siempre).

Reglas de la voz (`voz` de cada escena): frases naturales de 1–2 líneas; siglas escritas como se
dicen ("pe ese a", "ce ge ce", "be ge ese" para BGS); evita nombres de rareza en inglés en la voz
(dilos en pantalla); sin emojis. Reglas de pantalla: mayúsculas cortas en `titulo`/`destacado`;
`fuente` obligatoria ("Fuente: Medio · 3 dic. 2026" o "Fuentes: A (25 nov.) y B (3 dic. 2026)");
`etiqueta` tipo "NOTICIA POKÉMON TCG", "GRADEO POKÉMON TCG", "ÚLTIMA HORA TOPPS", "¿SABÍAS QUE…?";
nunca "#" delante de números de carta.

### 6. Presentadora (vidIQ)
1. `vidiq_balance`. Pide precio con `vidiq_generate_video` y `quoteOnly: true` (7 s, minimax-h3,
   768p, 9:16). Si los créditos **no** lo cubren, quita la escena `presentador` (la portada pasa a
   ser la primera, con el gancho en su `voz`) y dilo en la entrega.
2. Si lo cubren, genera con esos mismos argumentos y `expectedCredits` = precio:
   - `startFrameUrl`: `https://cdn.jsdelivr.net/gh/laparcelitadelascartas-design/area151-media@6a69dc0b1969324bc4cd5b9055d59c9375f56428/reels/presentador/presentadora-area151-logo.jpg`
   - `prompt`: "Photorealistic news intro shot. The AREA151 presenter from the start frame, a young
     woman with a dark ponytail and black bomber jacket, looks straight into the camera and
     delivers a short, energetic breaking-news hook with a lively expression and one natural hand
     gesture. Static locked-off camera, waist-up framing kept the same. The studio behind her
     stays still: shelves of trading card boxes, purple and lavender lighting, and the round
     glowing AREA151 sign on the wall keeps its exact design."
   - `spokenLine`: el gancho; `spokenLanguage` "es"; `duration` 7; `voiceover` "off_not_suited";
     `lookIntent` "described".
   (En la tarea programada el dueño ya ha aprobado este gasto: un clip por vídeo, nunca más.)
3. `vidiq_job_poll` hasta "completed" y toma el enlace del vídeo. Bájalo con GitHub: escribe
   `reels/descargas/<id>-presentador.json` con
   `{"archivos": [{"url": "<enlace>", "destino": "reels/presentador/<id>.mp4"}]}`, haz commit y
   push, y espera (`git pull --rebase --autostash` cada 15 s, hasta 5 min) a que aparezca `reels/descargas/<id>-presentador.ok`.
   Si trae error, vuelve a pedir el enlace con `vidiq_job_poll` (los enlaces caducan) y repite una vez.
4. Mira 2–3 fotogramas del clip: si la cara o el logo salen deformados, avisa en la entrega.

### 7. Voz en off (GitHub Actions, gratis)
`python3 tools/video_noticia.py pedir reels/specs/<id>.json`, commit y push del pedido
(`reels/voz/pedidos/<id>.json`) junto con el spec y las imágenes. Espera (`git pull --rebase --autostash` cada 15 s,
hasta 5 min) a `reels/voz/<id>/voz.json`. Si no llega, mira el estado en
`https://api.github.com/repos/laparcelitadelascartas-design/area151-media/actions/runs?per_page=3`.

### 8. Montar y revisar
`python3 tools/video_noticia.py fotos reels/specs/<id>.json` y mira con Read los fotogramas de
`/tmp/fotos_<id>/`: nada cortado ni solapado, nada importante fuera de y=320–1400, el rótulo no
tapa la cara, imágenes correctas, sin erratas. Si algo falla, cambia el spec (textos más cortos,
`alto` de imagen más bajo) y repite. Luego
`python3 tools/video_noticia.py render reels/specs/<id>.json` (comprueba que el audio queda
cerca de -14 LUFS y el vídeo pesa menos de 19 MB) y mira 3–4 fotogramas del MP4 final.

### 9. Guardar
- Commit y push del MP4 (`reels/<id>.mp4`), la portada, el spec, las imágenes y el clip.
  `git rev-parse HEAD` → SHA. URL pública:
  `https://cdn.jsdelivr.net/gh/laparcelitadelascartas-design/area151-media@<SHA>/reels/<id>.mp4`
  (igual para la portada). Comprueba que responde con
  `curl -sI <url>` (si no hay red en el shell, sigue: lo comprobará la publicación).
- Sube el MP4 a Drive › Vídeo › OUT con `create_file` (`base64Content` por referencia
  `sha256:<hash>:<ruta absoluta>`, `contentMimeType` "video/mp4",
  `disableConversionToGoogleType` true, título "AAAA-MM-DD · <tema en 3–5 palabras> · reel.mp4").

### 10. Pie de foto
3–5 líneas: titular, el dato clave con contexto, la pregunta a la audiencia, la línea de fuentes
y 3–6 hashtags del tema (#pokemon #pokemontcg #onepiececardgame #topps #megacracks…). Nunca
#AREA151; nunca "#" delante de números de carta.

### 11. Entregar y esperar el OK
1. `SendUserFile` con el MP4 (status "proactive").
2. `SendUserMessage`: tema y por qué se eligió (1 frase), el pie de foto completo, las fuentes con
   enlace, si lleva presentadora (y créditos de vidIQ que quedan) y el enlace al vídeo en Drive.
   Termina con: "¿Lo publico en Instagram y TikTok? Respóndeme «ok» o dime qué cambio."
3. `PushNotification` (status "proactive"): "Vídeo TCG listo: <tema>. ¿Lo publico?"
4. **Para aquí.** No publiques nada sin el OK del dueño en este chat.

### 12. Publicar (solo tras el OK)
- **Instagram (Reel)**: Windsor `execute_action`, connector "instagram", action
  "create_video_post", account "17841477091526097", params
  `{"video_url": <URL jsDelivr del MP4>, "caption": <pie>, "cover_url": <URL jsDelivr de la portada>,
  "share_to_feed": true, "is_ai_generated": true}`.
- **TikTok**: `vidiq_video_upload` con `url` = URL jsDelivr del MP4 → `uploadId`;
  `vidiq_social_post_draft_create` con `media` [{type "video", id uploadId}], `text` = pie y
  destino `{"platform": "TIKTOK", "platformAccountId": "_0009RwpsoPsgK2CMSHoNsmEwsNILk3wVy9M",
  "privacyLevel": "PUBLIC_TO_EVERYONE", "allowComment": true, "musicUsageConfirmed": true,
  "isAiGenerated": true}`; luego `vidiq_social_post_publish` con `postId` y `revision`.
- Si una falla, no busques otras vías: di el error exacto.
- Añade a `reels/registro.md`:
  "- AAAA-MM-DD · temática · noticia en pocas palabras · enlace de la fuente · reels/<id>.mp4 ·
  presentadora sí/no · IG <id o error> · TikTok <id o error>", commit y push, y confirma al dueño
  con los enlaces.
- Si el dueño pide cambios en vez de OK: cámbialo, vuelve a montar y a enviar, y espera otro OK.

No hagas nada más en las cuentas conectadas: no comentes, no respondas comentarios y no
publiques historias ni otros posts.
