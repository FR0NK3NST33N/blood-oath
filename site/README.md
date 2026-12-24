# Blood Oath documentation

From this directory, use Node.js 24 and run

```sh
npm ci --ignore-scripts
npm run build
```

Open `dist/index.html` directly. The build emits static pages with relative URLs, local fonts, and a search index. Internal links and repository file references are checked during the build.

Edit `introduction.md` for the landing page. The navigation in `build.mjs` maps each other page to a Markdown file or a heading in the root README. Update the mapping when renaming or splitting sections.

In the GitHub repository, select **Settings → Pages → Build and deployment → Source → GitHub Actions**. The Documentation workflow checks pull requests and publishes from main when Markdown, site files or the workflow change. It also supports manual deployment from main.

## Link previews

Add a short summary to `descriptions.json` for each new page ID. The build uses it for search descriptions, Open Graph and X cards, and fails if a summary is missing.

`cards.mjs` renders 1200 × 630 PNGs from the site artwork and bundled fonts. Image filenames include a content hash. The canonical site URL in `build.mjs` supplies absolute links for social crawlers. Update it if the site moves.
