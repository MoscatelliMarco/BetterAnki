# BetterAnki landing page

Run `npm ci` and `npm run dev` from this folder. Use `npm run build` to generate the static site and `npm run preview` to check the output locally.

## Cloudflare Workers

In **Workers & Pages → Create an app → Continue with GitHub**, select the BetterAnki repository. Make sure the branch you connect contains the website's Wrangler configuration.

| Setting | Value |
| --- | --- |
| Worker name | `betteranki` |
| Root directory | `website` |
| Build command | `npm run build` |
| Deploy command | `npx wrangler deploy` |
| Build variable | `NODE_VERSION=22.23.2` |

Use the same Worker name in the dashboard and in `wrangler.jsonc`. Cloudflare serves the compiled site from `dist` using Workers Static Assets.

For a manual deployment, run the build and select **Upload your static files** in the dashboard. Upload the `dist` folder with `index.html` at its root.

For Cloudflare Pages, set the root directory to `website`, the build command to `npm run build`, and the output directory to `dist`.

The interactive study page at `/study.html` shares views and styles with the desktop add-on. Build from the repository checkout so Vite can read `../betteranki`. The website seeds a sample collection and stores reviews, basic cards and settings in browser local storage. Its interval scheduler is independent of Anki Desktop. AnkiWeb sync and running an MCP server require the desktop app.

Choose a color above the demo’s light/dark switch or in **Settings → General → Main color**. The landing page, embedded demo and full-screen study view share the same color in this browser. The desktop add-on saves its own choice.

In a review, use **Look up**, select text, or double-click the card to try a search or preview an AI prompt. All assistants share the same local preview. Simulated search results use the bundled sample cards and placeholder text. The demo sends no queries to external services. The Sync indicator illustrates desktop states while changes remain in browser storage.
