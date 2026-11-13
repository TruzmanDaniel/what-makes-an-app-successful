# Recolección de datos por API

*What makes an app successful?* · Equipo 6 · Web Analytics, UC3M

En esta parte, **la única tienda con API es Apple**. Google Play no tiene API pública de catálogo: la *Google Play Developer API* solo da datos de **tus propias apps** [3]. Por eso toda la parte de Google Play va por scraping.

Cada dato indica de dónde sale:
- **[n]:** documentación oficial (lista al final);
- **[P]:** prueba nuestra, hecha el 28-10-2026 o el 13-11-2026 desde España.

---

## 1. APIs disponibles

### A. iTunes Lookup API (la principal)

- **Para qué:** los datos de apps que ya conoces por su id.
- **URL:** `https://itunes.apple.com/lookup` [1]
- **Parámetros:**
  - `id`: uno o varios ids separados por comas [1];
  - `bundleId`: identificador del paquete, también varios [P] (no aparece en la documentación);
  - `country`: código del país (`es`, `us`...) [1];
  - `entity=software` junto con un `artistId` en `id`: todas las apps de un desarrollador [1] [P].
- **Devuelve:** nombre, desarrollador, categoría (`primaryGenreId`), precio, **valoración media y número de valoraciones**, fecha de lanzamiento, fecha de la última versión, tamaño, clasificación por edad e idiomas [P].
- **No devuelve:** descargas, ingresos ni apps relacionadas [P].
- **Ojo:**
  - la valoración y el número de valoraciones **cambian según el país** [P]. Por ejemplo, Strava tenía 4,66 con 35.702 valoraciones en España y 4,81 con 381.348 en EE. UU. el 13-11-2026;
  - esos dos campos los devuelve, pero **Apple no los documenta**: no están en la tabla oficial de campos [1] [P].

### B. iTunes Search API

- **Para qué:** encontrar una app concreta por nombre (por ejemplo, al emparejar las dos tiendas).
- **URL:** `https://itunes.apple.com/search?term=...&entity=software&country=es&limit=200` [1]
- **Limitación:**
  - `limit` admite como máximo 200 [1];
  - **no tiene paginación**: `offset` devuelve otra vez los mismos resultados, y con `limit=200` obtuvimos 171 [P].

  No sirve para recoger muchas apps.

### C. RSS de rankings

- **Para qué:** la lista de apps de partida.
- **Por categoría (feed antiguo):** `https://itunes.apple.com/{país}/rss/{ranking}/limit=100/genre={id}/json` [P]
  - `{ranking}` puede ser `topfreeapplications`, `toppaidapplications` o `topgrossingapplications` (top de ingresos);
  - devuelve 100 apps como máximo, aunque se pidan 200 [P];
  - Apple ya no documenta este feed.
- **General (feed nuevo):** `https://rss.marketingtools.apple.com/api/v2/{país}/apps/top-free/100/apps.json` [2] [P]. Sin filtro de categoría.

### D. RSS de reseñas

- **Para qué:** el texto de las reseñas.
- **URL:** `https://itunes.apple.com/{país}/rss/customerreviews/page={1-10}/id={appId}/sortby=mostrecent/json` [P]
- **Devuelve:** 50 reseñas por página, hasta **500 por app y país** (la página 10 respondió con 50) [P]. Cada una trae valoración, título, texto, versión de la app, fecha y votos de utilidad.
- **No se guarda** el nombre del autor: es un dato personal [5].
- Apple no documenta este feed.

### E. Kaggle API (opcional)

- **Para qué:** descargar el dataset de 2021 (2,3 millones de apps de Google Play) [6].
- **Credenciales:** se configuran con las variables de entorno `KAGGLE_USERNAME` y `KAGGLE_KEY` [4]. **Nunca** se escriben en el código ni se suben al repositorio.

### Normas para todas las APIs de Apple

- Unas **20 llamadas por minuto** según Apple [1]: esperad **3 segundos** entre llamadas.
- Pedid **varios ids en cada llamada** [1]. Hemos probado con 50 [P]; el máximo real está por confirmar.
- Guardad **el JSON original** de cada respuesta, con la fecha.

### Ids de categoría de Apple (para el RSS)

| Id | Categoría | Id | Categoría |
|---|---|---|---|
| 6000 | Business | 6013 | Health & Fitness |
| 6002 | Utilities | 6014 | Games |
| 6003 | Travel | 6015 | Finance |
| 6005 | Social Networking | 6016 | Entertainment |
| 6007 | Productivity | 6017 | Education |
| 6008 | Photo & Video | 6023 | Food & Drink |
| 6011 | Music | 6024 | Shopping |
| 6012 | Lifestyle | 6020 | Medical |

*Pendiente de comprobar.* La tabla se escribió de memoria. El 6013 (Health & Fitness) sí está comprobado [P]. Para verificar el resto, comparad el `primaryGenreId` y el `primaryGenreName` que devuelve Lookup.

---

## Fuentes

1. Apple. *iTunes Search API* (Search y Lookup: parámetros, campos y límite de unas 20 llamadas por minuto). Apple Performance Partners. <https://performance-partners.apple.com/search-api>
2. Apple. *RSS Feed Generator* (feeds v2 de rankings). <https://rss.marketingtools.apple.com/>
3. Google. *Google Play Developer API*. Google for Developers. <https://developers.google.com/android-publisher>
4. Kaggle. *Kaggle API* (instalación y credenciales). <https://github.com/Kaggle/kaggle-api>
5. Reglamento (UE) 2016/679 (RGPD), art. 4: definición de dato personal. <https://eur-lex.europa.eu/eli/reg/2016/679/oj>
6. Prakash, G. (2021). *Google-Playstore Dataset*. Kaggle. <https://www.kaggle.com/datasets/gauthamp10/google-playstore-apps>

**[P] Pruebas propias:** llamadas hechas con `requests` desde España los días 28-10-2026 y 13-11-2026. Los resultados pueden cambiar con el tiempo, sobre todo en los feeds que Apple no documenta.
