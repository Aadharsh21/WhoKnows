import type { NextConfig } from "next";

// Static export for GitHub Pages. The site lives under /WhoKnows (or /WhoKnows/next for the preview),
// so every asset path is prefixed with the base path from the environment.
const basePath = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

const config: NextConfig = {
  output: "export",
  basePath,
  assetPrefix: basePath || undefined,
  trailingSlash: true,
  images: { unoptimized: true },
  reactStrictMode: true,
};

export default config;
