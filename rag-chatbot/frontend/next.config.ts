import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Company chats moved from /c/{slug} to /{slug}; keep old shared links working.
  async redirects() {
    return [{ source: "/c/:slug", destination: "/:slug", permanent: false }];
  },
  webpack: (config) => {
    config.watchOptions = {
      poll: 1000,
      aggregateTimeout: 300,
    };
    return config;
  },
};

export default nextConfig;
