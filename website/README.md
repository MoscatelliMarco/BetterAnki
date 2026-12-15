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

The interactive dashboard and statistics use fictional data. Review and Browse use screenshots copied from `docs/images`. Keep those copies and the icon from `betteranki/web/icon.svg` in `public` so this folder builds independently.
