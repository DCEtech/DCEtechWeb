---
name: postlabs
description: "Use when Daniel runs /postlabs with a path to a .md file in the DCEtechWeb repo: prepares the blog post and its images and previews it locally with make devserver, without committing."
---

# postlabs: preparar un post y verlo en local

Uso: `/postlabs ~/Descargas/ejemplo.md`. La ruta llega en `$ARGUMENTS`.
Se ejecuta en la raíz del repo DCEtechWeb (danielcejudo.com, Pelican 4.12.0, sin plugins).
NUNCA hace commit ni push: eso es trabajo de `/postprod`.

## 1. Comprobaciones previas (si algo falla, para y explícalo)
- La ruta existe y termina en `.md`. Si no, pide la ruta correcta.
- Estás en la raíz del repo (existen `pelicanconf.py` y `content/`).
- `git status --porcelain`: si hay cambios ajenos al post, avisa antes de seguir.
- `git pull origin main` para partir de lo último.
- Pelican disponible: `conda run -n dcetechweb pelican --version` debe dar 4.12.0.
  Si falla, indica: `conda activate dcetechweb && python -m pip install pelican==4.12.0 markdown==3.11.1`.

## 2. Revisión del inglés
Carga y sigue la skill `english-post-review`: corrige manteniendo la voz de Daniel y,
al final, lista cada corrección (original → corregido → por qué, en español).

## 3. Front-matter
Debe tener, en este orden: `Title`, `Date` (YYYY-MM-DD), `Category`, `Tags`, `Slug`,
`Author: Daniel` (singular, no `Authors`), `Description` (≤160 caracteres: el tema la
imprime como `<meta name="description">`) y `Summary`.
- Reutiliza una categoría existente (mira el resto de `content/*.md`) salvo que Daniel pida otra.
- Si falta `Slug`, créalo en kebab-case a partir del título.
- Si falta un dato que no puedes deducir, pregunta.

## 4. Estilo de los posts de Daniel
Los posts nuevos van en Markdown limpio: `article.html` añade la clase `prose` a todo post sin
`Layout: legacy`, y `custom.css` da a `.entry-content.prose` los márgenes y tamaños de h2, h3,
párrafos, listas, tablas y código. Antes de empezar, mira `custom.css`, `article.html` y el post
más reciente de `content/`: si el estilo del blog ha cambiado, sigue el del post más reciente.
- Títulos con `##` y subtítulos con `###`.
- Enlaces a otros posts con `{filename}nombre-del-archivo.md`. 

- Párrafos separados solo por una línea en blanco. NUNCA añadas `<br>` ni `<span class="sub-title">`:
  en modo `prose` duplicarían el espacio.
- No añadas `Layout: legacy`: es solo para los posts antiguos que ya separan con `<br>`.
- Si el post tiene comentarios `<!-- EDIT ... -->` o textos `EDIT BEFORE PUBLISHING`, resuélvelos
  (preguntando a Daniel lo que no puedas deducir) o avisa: no pueden llegar a producción.
- No cambies nada dentro de bloques de código (```), incluidos los que van dentro de citas `>`.
- Bloques de código siempre con lenguaje (```bash, ```python, ```text...).
- Si el post enlaza código propio, añade el enlace al repositorio.
- Si el post tiene listas o tablas, comprueba que `content/css/custom.css` contiene las reglas
  `.entry-content ul/ol/table`. Si faltan, avisa (no las añadas sin explicar por qué).

## 5. Imágenes
Daniel deja las fotos en la misma carpeta que el `.md` (o en una subcarpeta) y las enlaza con
ruta relativa, p. ej. `![Alt text](foto.png)` o `![Alt text](img/foto.png)`. También puede
usar ya `{static}/images/foto.png`. Las URLs `http(s)://` se dejan tal cual.

Para cada imagen local:
1. Localízala respecto a la carpeta del `.md`; si la ruta es `{static}/images/x`, búscala junto
   al `.md` o en `content/images/`. Si no existe en ningún sitio, PARA y di cuál falta.
2. Nombre final: minúsculas, kebab-case, sin espacios ni acentos, misma extensión.
   Si ya existe en `content/images/` un archivo con ese nombre y distinto contenido
   (compara con `cmp`), anteponle el slug: `<slug>-<nombre>`. Nunca sobrescribas una imagen
   de otro post.
3. Cópiala a `content/images/` (no muevas ni borres el original de Descargas).
4. Reescribe la referencia en el post a `{static}/images/<nombre-final>`.
5. Texto alternativo: si está vacío o es genérico (`image`, `img.png`, `foto`), propón uno
   descriptivo en inglés y menciónalo en el informe (accesibilidad y SEO).
6. Si pesa más de 500 KB, avisa y sugiere comprimirla (p. ej. `cwebp -q 80` o `jpegoptim`),
   pero no la conviertas sin que Daniel lo pida.

## 6. Guardar en el repo
- Destino: `content/<slug>.md` (sin espacios ni caracteres especiales).
- Si ya existe, enseña la diferencia y pregunta antes de sobrescribir.
- No modifiques el archivo de origen en `~/Descargas`.

## 7. Compilar y lanzar la vista previa
1. `conda run -n dcetechweb make html`: debe terminar en `Done:` sin `ERROR`. Revisa los `WARNING`
   que mencionen el post o sus imágenes (`Unable to find` = ruta mal) y corrígelos.
2. Lanza en segundo plano: `conda run -n dcetechweb --no-capture-output make devserver PORT=8000`.
3. Comprueba que `output/<slug>.html` existe y que cada imagen está en `output/images/`.

## 8. Informe final (breve, en español)
- URL: `http://127.0.0.1:8000/<slug>.html`
- Lista de correcciones de inglés (paso 2) y cambios de front-matter/estilo.
- Imágenes copiadas (nombre original → nombre final, peso) y textos alternativos propuestos.
- Avisos pendientes (imágenes pesadas, CSS, warnings).
- Siguiente paso: "Si todo está bien, `/postprod <misma ruta>`".