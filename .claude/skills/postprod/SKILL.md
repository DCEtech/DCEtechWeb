---
name: postprod
description: "Use when Daniel runs /postprod with a path to a .md file in the DCEtechWeb repo: publishes a post already prepared and previewed with /postlabs by committing and pushing it to main."
---

# postprod: publicar un post ya revisado

Uso: `/postprod ~/Descargas/ejemplo.md`. La ruta llega en `$ARGUMENTS`.
Publicar = push a `main`; GitHub Actions compila con Pelican y despliega en `gh-pages`.
NUNCA uses `make github` ni hagas push a `gh-pages`: eso pisaría el despliegue del CI.

## 1. Localizar el post preparado
- Lee el `Slug` del front-matter del archivo de `$ARGUMENTS`; si no tiene, derívalo del título
  como lo hace `/postlabs`.
- El post debe existir en `content/<slug>.md` y tener ya el formato de `/postlabs`
  (front-matter completo, Markdown limpio y ningún `EDIT` pendiente). Si queda algún
  `<!-- EDIT` o `EDIT BEFORE PUBLISHING`, PARA: no se publica con huecos.
- Si no existe o no está preparado: PARA y di "Primero `/postlabs <ruta>` y revísalo en local".
  No publiques nada que no haya pasado por la vista previa.
- Si el archivo de `~/Descargas` es más reciente que `content/<slug>.md`, avisa: puede que Daniel
  haya editado el original después de la vista previa. Pregunta si rehacer `/postlabs`.

## 2. Parar la vista previa
Si hay un `make devserver` / `pelican -lr` lanzado en esta sesión, páralo.

## 3. Compilación limpia
`conda run -n dcetechweb make html` debe terminar en `Done:` sin `ERROR`. Si falla, para y
muestra el error.

## 4. Qué se sube (revisión obligatoria)
- `git status --porcelain`.
- Añade SOLO: `content/<slug>.md`, las imágenes nuevas que usa el post en `content/images/`,
  el código de ejemplo que enlaza el post (p. ej. `examples/<carpeta>/`; si no se sube, el enlace
  del post daría 404)
  y `content/css/custom.css` si cambió para este post.
- Nunca: `output/`, `.venv/`, `__pycache__`, ni archivos que no tengan que ver con el post.
- Si hay otros cambios sin commitear, no los toques y menciónalos al final.
- Enseña `git diff --cached --stat` en el informe.

## 5. Commit y push
- Mensaje: `post: <Title>` (añade ` + <qué>` si incluye CSS o imágenes).
- `git pull --rebase origin main` y después `git push origin main`.
- Si el push falla, NO fuerces (`--force`); muestra el error y para.

## 6. Verificar el despliegue
- Si `gh` está disponible: `gh run list --limit 1` y `gh run watch` sobre ese run.
- Si no: indica que revise github.com/DCEtech/DCEtechWeb → Actions.
- Si el run falla, muestra el paso y el log que falla.

## 7. Informe final (breve, en español)
- Archivos subidos y hash del commit.
- Estado del run de Actions.
- URL: `https://www.danielcejudo.com/<slug>.html` (con `Ctrl+Shift+R` si sale la versión cacheada).