# BetterAnki landing page

Run `npm ci` and `npm run dev` from this folder. Use `npm run build` to generate the static site and `npm run preview` to check the output locally.

For Cloudflare Pages, set the root directory to `website`, the build command to `npm run build`, and the output directory to `dist`. For direct upload, use the contents of `website/dist`.

The interactive dashboard uses sample data. The other views use screenshots copied from `docs/images`. Keep those copies and the icon from `betteranki/web/icon.svg` in `public` so this folder builds independently.
