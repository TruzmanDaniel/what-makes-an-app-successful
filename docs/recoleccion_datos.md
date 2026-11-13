# Recolección de datos: qué se puede sacar de cada tienda y cómo

*What makes an app successful?* · Equipo 6 · Web Analytics, UC3M

Comprobado el **13-11-2026** desde España, solo con herramientas de clase (`requests`, BeautifulSoup, Scrapy). Las páginas se pidieron con `hl=en&gl=es` (Google Play) y `country=es` (Apple).

---

## Resumen

| | Google Play | App Store |
|---|---|---|
| **API pública de catálogo** | No existe | Sí: iTunes Search y Lookup (oficial, gratis, sin clave) |
| **Cómo se obtienen los datos** | Scraping de la página de cada app (Scrapy + BeautifulSoup) | API con `requests`; scraping solo para "You Might Also Like" |
| **Descargas** | Sí: rango ("100M+") **y número exacto** | **No** (se usa el número de valoraciones) |
| **Valoración y nº de valoraciones** | Sí, más el histograma de 1 a 5 estrellas | Sí, **por país** |
| **Apps relacionadas (red)** | "Similar apps": 6 visibles + lista completa de ~50 | "You Might Also Like": ~10 |
| **Reseñas** | Solo 3 en el HTML | Hasta 500 recientes por país (feed oficial) |
| **Rankings** | Página de categoría: ~50 apps | Top gratis, de pago y **de ingresos** por categoría (100) |
| **Selenium necesario** | Solo para más de 3 reseñas | No |

---

## 1. Google Play

### 1.1 Qué permite robots.txt

- **Permitido:** las páginas de app (`/store/apps/details`), las de categoría y las listas de "Similar apps" (`/store/apps/collection/cluster`).
- **Prohibido:** `/store/search`, `/store/getreviews`, `/store/apps/datasafety*`, `/store/xhr` y `/apps`.

Por eso **no usamos el buscador** y **no pedimos reseñas a su servidor interno**.

### 1.2 Página de cada app

`https://play.google.com/store/apps/details?id=com.strava&hl=en&gl=es` devuelve ~1,1 MB de HTML ya renderizado: **no hace falta JavaScript**. Los datos están en tres sitios:

**a) Texto visible** (BeautifulSoup)

| Dato | Cómo aparece | Ejemplo (Strava) |
|---|---|---|
| Rango de descargas | "100M+ Downloads" | 100M+ |
| Anuncios | "Contains ads" | no |
| Compras dentro de la app | "In-app purchases" | sí |
| Última actualización | "Updated on Nov 10, 2026" | 10-11-2026 |
| Novedades | Sección "What's new" | texto |
| Seguridad de datos | Sección "Data safety" (resumen) | texto |

**b) Bloque JSON-LD** (`<script type="application/ld+json">`), datos estructurados

`name`, `applicationCategory` (p. ej. `HEALTH_AND_FITNESS`), `contentRating`, `author.name` (desarrollador), `aggregateRating.ratingValue` y `ratingCount`, `offers.price` y `priceCurrency`.

**c) Bloque de datos incrustado `ds:5`** (un `<script>` con `AF_initDataCallback`)

Lo usa la propia página y contiene datos que no se ven:

| Dato | Ejemplo (Strava) | Ejemplo (Duolingo) |
|---|---|---|
| Rango de descargas | 100,000,000+ | 500,000,000+ |
| **Descargas exactas** | **138.152.271** | **996.152.277** |
| Histograma 1★…5★ | 59.538 · 15.876 · 44.396 · 182.664 · 915.109 | … |
| Nº de reseñas con texto | 17.593 | 296.322 |
| **Fecha de lanzamiento** | Jun 9, 2011 | May 29, 2013 |

**Consecuencias:**
- **Las descargas exactas** permiten medir el alcance mucho mejor que el rango.
- **La fecha de lanzamiento está en el HTML**, así que no hace falta Selenium para ella (en la presentación dijimos que sí).
- **Ojo:** este bloque no está documentado y se lee por posiciones. Si Google cambia la página, hay que ajustar los índices. Por eso se guarda siempre el HTML original.

### 1.3 "Similar apps" (la red)

- La sección "Similar apps" muestra **6 apps**. Hay que distinguirla de "More by <desarrollador>", que es otra sección.
- Tiene un enlace a la **lista completa (~50 apps)** en `/store/apps/collection/cluster?gsr=…`. **Solo funciona si se añade `&hl=en&gl=es`** al enlace; sin eso devuelve 404.
- En apps muy populares, las "similares" son otras apps populares, no del mismo tema. Por ejemplo, Duolingo → Spotify, WhatsApp, ChatGPT, Pinterest, Netflix, Snapchat. Google calcula estas recomendaciones con datos de co-instalación, así que la red depende en parte de la propia popularidad. Hay que tenerlo en cuenta al interpretarla.

### 1.4 Página de categoría

`/store/apps/category/HEALTH_AND_FITNESS?hl=en&gl=es` contiene **~50 apps** en el HTML inicial, más enlaces a sus subsecciones. Para ampliar la muestra:
- seguir las "Similar apps" de cada app (lo hace el spider);
- o desplazarse por la página de categoría con Selenium.

### 1.5 Reseñas

- El HTML solo trae **3 reseñas** por app.
- Para ver más hay que abrir "See all reviews" y desplazarse, es decir, **Selenium**. Además, la ruta interna de reseñas está prohibida en robots.txt.
- **Recomendación:** sacar las reseñas del App Store (§2.4) y, en Google Play, quedarse con el histograma y las 3 reseñas del HTML.

### 1.6 Lo que Google Play no da

Ingresos, usuarios activos, retención, descargas por país y un histórico. La evolución en el tiempo solo se consigue haciendo nosotros varias capturas.

---

## 2. App Store

### 2.1 iTunes Lookup API (fuente principal de iOS)

`GET https://itunes.apple.com/lookup?id=426826309,570060128&country=es`

- **Varios ids por llamada**, separados por comas.
- **Búsqueda por `bundleId`** (`lookup?bundleId=com.strava.stravaride,…`), útil para emparejar con Google Play.
- **Límite:** unas 20 llamadas por minuto, así que hay que esperar 3 s entre llamadas.

**Campos útiles:**

| Grupo | Campos |
|---|---|
| Identidad | `trackId`, `trackName`, `bundleId`, `artistId`, `artistName`, `sellerName` |
| Categoría | `primaryGenreId` (usar este, no el nombre traducido), `primaryGenreName`, `genreIds` |
| **Éxito** | `averageUserRating`, `userRatingCount`, y los mismos para la versión actual |
| Monetización | `price`, `currency` |
| Fechas y versión | `releaseDate`, `currentVersionReleaseDate`, `version`, `releaseNotes` |
| Otros | `fileSizeBytes` (texto), `contentAdvisoryRating`, `languageCodesISO2A`, `minimumOsVersion`, `supportedDevices` |

**La valoración depende del país.** Strava tiene 4,66 con 35.702 valoraciones en España y 4,81 con 381.348 en EE. UU. Esto es lo que permite el mapa por países.

**No da:** descargas, ingresos, histograma ni apps relacionadas.

### 2.2 iTunes Search API

`GET https://itunes.apple.com/search?term=fitness&entity=software&country=es&limit=200` devolvió 171 resultados. **No tiene paginación**, así que no sirve para muestrear a gran escala: solo para encontrar una app concreta.

### 2.3 Rankings (RSS)

| Feed | URL | Resultado |
|---|---|---|
| Top general (v2) | `rss.marketingtools.apple.com/api/v2/es/apps/top-free/100/apps.json` | 100 apps, sin filtro de categoría |
| Top gratis por categoría | `itunes.apple.com/es/rss/topfreeapplications/limit=200/genre=6013/json` | 100 apps |
| Top de pago por categoría | `…/toppaidapplications/…` | 94 apps |
| **Top de ingresos por categoría** | `…/topgrossingapplications/…` | 100 apps |

Los ids de categoría van de 6000 a 6027 (por ejemplo, 6013 es Health & Fitness). El feed por categoría es antiguo y Apple ya no lo documenta, pero funciona.

**El ranking de ingresos** es lo más cercano a un dato de ingresos que existe gratis. Puede servir como **medida extra de éxito en iOS** (posición en el top de ingresos).

### 2.4 Reseñas (RSS oficial)

`https://itunes.apple.com/es/rss/customerreviews/page=1/id=426826309/sortby=mostrecent/json`

- 50 reseñas por página; la página 10 también funcionó, así que hay **hasta 500 reseñas recientes por app y país**.
- Campos: valoración, título, texto, versión de la app, fecha y votos de utilidad.
- **No guardamos el autor** (dato personal).

### 2.5 Página web: "You Might Also Like" (la red de iOS)

- `https://apps.apple.com/es/app/id426826309?l=en-GB` devuelve el HTML ya renderizado.
- robots.txt solo prohíbe `/api/*`, `/v1/*`, `/WebObjects/*`, `/includes/*` y las búsquedas, así que **las páginas de app están permitidas**.
- Secciones: Ratings & Reviews, What's New, App Privacy, Information, **More by <desarrollador>** y **You Might Also Like** (10 apps en el caso de Strava).
- **Cuidado:** los términos de uso de la web de Apple restringen el acceso automatizado. Por eso solo se usa para la red, sobre las apps de la muestra y despacio (5 s entre páginas).

---

## 3. Otras fuentes

| Fuente | Para qué |
|---|---|
| **Kaggle "Google-Playstore" (2,3 M apps, 2021)** | Comparar nuestra muestra con el catálogo completo. Revisar su licencia antes de cualquier uso comercial. |
| **Sensor Tower, AppTweak, data.ai** | No se usan: son de pago y opacos. Solo se citan en el estado del arte. |

---

## 4. Qué cambia respecto a la presentación

| Dijimos | Ahora sabemos |
|---|---|
| Selenium para la fecha de lanzamiento | **No hace falta:** está en el HTML (`ds:5`) |
| Selenium para las reseñas | En Google Play sí, pero ofrece poco y la ruta interna está prohibida. **Mejor usar el feed de reseñas de Apple.** |
| Descargas solo por rango | Google Play da también **el número exacto** |
| Sin dato de ingresos | Apple publica el **top de ingresos por categoría** (posición, no euros) |

---

## 5. Código del repositorio

| Archivo | Qué hace |
|---|---|
| `src/googleplay/parse.py` | Extrae los datos de una página de app, sus "Similar apps" y los ids de una página de categoría |
| `src/googleplay/spider.py` | Spider de Scrapy: categoría → apps → "Similar apps" (respeta robots.txt, pausas, caché) |
| `src/appstore/itunes.py` | Rankings, Lookup por lotes, valoraciones por país y reseñas |
| `src/appstore/web.py` | "You Might Also Like" y "More by" de la página web |

Las pruebas del 13-11-2026 confirmaron `parse.py`, `itunes.py` y `web.py` con datos reales. **El spider (`spider.py`) aún no está validado:** en la única prueba no devolvió resultados y hay que revisarlo.

---

## 6. Normas de recolección (para todo el equipo)

- Respetar robots.txt (`ROBOTSTXT_OBEY = True` en Scrapy).
- Pausas: 2 s o más en Google Play, 3 s en la API de Apple y 5 s en la web de Apple.
- Guardar siempre el HTML y el JSON originales, con la fecha de la captura.
- No guardar nombres de usuario ni fotos de las reseñas.
- No subir los datos recogidos a GitHub (están en `.gitignore`) ni redistribuirlos.
