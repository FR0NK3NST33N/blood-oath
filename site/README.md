# Blood Oath documentation

From this directory, use Node.js 24 and run

```sh
npm ci --ignore-scripts
npm run build
```

Open `dist/index.html` directly. The build emits static pages with relative URLs, local fonts, and a search index. Internal links and repository file references are checked during the build.

Edit `introduction.md` for the landing page. The navigation in `build.mjs` maps each other page to a Markdown file or a heading in the root README. Update the mapping when renaming or splitting sections.

In the GitHub repository, select **Settings → Pages → Build and deployment → Source → GitHub Actions**. The Documentation workflow checks pull requests and publishes from main when Markdown, site files or the workflow change. It also supports manual deployment from main.
