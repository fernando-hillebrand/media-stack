# Contenido infantil con audio dual (original + español)

Objetivo: que las películas y series infantiles se bajen con **dos pistas de
audio** (idioma original y español) y que Jellyfin reproduzca en español por
defecto para los chicos, con la opción de cambiar al original.

Son tres piezas:

| Pieza | Qué hace |
| --- | --- |
| **Sonarr / Radarr** | Perfil `Infantil (Dual)` que solo acepta releases con audio dual |
| **Jellyseerr** | Regla que manda automáticamente lo infantil a ese perfil |
| **Jellyfin** | Preferencia de audio en español para los usuarios chicos |

---

## 1. Sonarr / Radarr: perfil `Infantil (Dual)`

```bash
bash scripts/configure-dual-audio.sh
```

El script crea (o actualiza, es idempotente) en **ambas** apps:

| Custom Format | Condición | Score en el perfil |
| --- | --- | --- |
| `Audio Dual (Orig + Esp)` | El release trae el idioma **Original** de la obra **y** Spanish/Spanish (Latino) | 1000 |
| `Dual/Multi en título` | El nombre dice `DUAL`, `Dual Audio`, `MULTi`… | 500 |
| `Audio Español` | El release trae Spanish o Spanish (Latino) | 200 |

y el perfil `Infantil (Dual)` (clon del primer perfil existente, o del que
pases en `BASE_PROFILE`) con:

- **Minimum Custom Format Score = 500** → un release que sea solo inglés o
  solo español se rechaza; tiene que ser dual.
- **Upgrade Until Custom Format Score = 1700** → si ya bajó algo, sigue
  buscando una versión mejor (por ejemplo dual + español detectado).
- En Radarr, idioma del perfil = `Any` (el filtro de idioma lo hacen los
  custom formats; si quedara en `Original` descartaría lo que está en español).

Ajustes opcionales:

```bash
BASE_PROFILE="HD-1080p" MIN_SCORE=200 bash scripts/configure-dual-audio.sh
```

`MIN_SCORE=200` es más permisivo: acepta releases que traigan **al menos
español** aunque no sean duales (útil si para algún título no aparece
ninguna versión dual).

### Indexers: que existan releases duales

El perfil solo elige entre lo que devuelven los indexers. Para contenido
infantil dual hace falta tener en Jackett trackers con material en español
(muchos publican `DUAL Latino`/`Castellano`). Ver [INDEXERS.md](INDEXERS.md).

Muchos trackers marcan los releases como `MULTi` sin decir qué idiomas trae.
En Sonarr/Radarr, en `Settings → Indexers → [indexer] → Multi Languages`,
elegí `Original` y `Spanish` para que esos releases cuenten como duales.

### Títulos que ya pediste

El perfil aplica a lo nuevo. Para los que ya están en la biblioteca
(por ejemplo los dos que pediste en Jellyseerr):

1. Sonarr → `Series` / Radarr → `Movies` → seleccioná el título → **Edit**.
2. **Quality Profile** = `Infantil (Dual)` → Save.
3. **Search** (o `Search Monitored` en series). Si el archivo actual no es
   dual, el score queda por debajo del cutoff y Sonarr/Radarr lo reemplazan
   cuando encuentran una versión dual.

Para cambiar muchos de una: en la lista activá **Select Mode / Mass Editor**,
tildá los títulos y cambiá el Quality Profile en bloque.

---

## 2. Jellyseerr: mandar lo infantil al perfil dual automáticamente

Jellyseerr/Seerr tiene **Override Rules**: según el género, idioma o usuario
del pedido, cambia el perfil de calidad que se manda a Sonarr/Radarr.

1. `Settings → Services`.
2. Editá el servidor de **Radarr** → sección **Override Rules** → **Add Rule**:
   - Condición **Genre**: `Animation`, `Family` (podés agregar los dos).
   - Ajuste **Quality Profile**: `Infantil (Dual)`.
   - Guardar.
3. Editá el servidor de **Sonarr** → **Override Rules** → **Add Rule**:
   - Condición **Genre**: `Animation`, `Kids`, `Family`.
   - Ajuste **Quality Profile**: `Infantil (Dual)`.
   - Guardar.

> Si no ves el perfil nuevo en el desplegable, tocá **Test** en la
> conexión del servidor para que Jellyseerr vuelva a leer los perfiles.

Alternativas si preferís otro criterio:

- **Por usuario**: en la regla usá la condición *User* con las cuentas de los
  chicos: todo lo que pidan ellos se baja dual.
- **Manual**: habilitá `Settings → Users → [usuario] → Permissions → Advanced
  Requests` y al pedir elegís el perfil `Infantil (Dual)` a mano.

---

## 3. Jellyfin: que arranque en español

Con el archivo dual, Jellyfin elige la pista según la preferencia del usuario.
Para cada usuario infantil (`Dashboard → Users → [usuario]`, o desde la cuenta
del chico en `Settings → Playback`):

- **Audio language preference**: `Spanish; Castilian`.
- **Play default audio track regardless of language**: desactivado.

Los adultos pueden dejar la preferencia en el idioma original. Durante la
reproducción cualquiera puede cambiar la pista desde el ícono de audio.

---

## Troubleshooting

- **Un título no se baja nunca.** No hay release dual en tus indexers. En
  Radarr/Sonarr → **Interactive Search** mirá la columna de score y el motivo
  del rechazo (`Custom Formats score ... below minimum`). Opciones: sumar un
  tracker en español, bajar `MIN_SCORE` a 200, o elegir un release a mano.
- **El release dice DUAL pero sale con score 0.** El regex de
  `Dual/Multi en título` no matcheó la forma en que el tracker lo escribe.
  Editá el custom format en `Settings → Custom Formats` y agregá la variante.
- **Jellyfin reproduce en inglés.** Revisá la preferencia de audio del
  usuario (paso 3) y que el archivo tenga realmente dos pistas
  (`Media Info` del ítem → Audio).
