import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Cache Components is off for the MVP: every page here is per-user and dynamic.
  cacheComponents: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
