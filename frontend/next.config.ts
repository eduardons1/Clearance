import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The Docker build sets NEXT_STANDALONE. Standalone output creates symlinks, which
  // Windows refuses without Developer Mode, so local builds keep the default output.
  output: process.env.NEXT_STANDALONE ? "standalone" : undefined,
  // The browser calls /api/* on this origin and Next forwards it to the backend.
  // Rewrites are fixed at build time, so the Docker build sets API_URL.
  async rewrites() {
    const api = process.env.API_URL ?? "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
  experimental: {
    // The rewrite proxy cuts requests after 30 s by default. A local model can think for
    // minutes before its first token, which would drop the chat stream.
    proxyTimeout: 10 * 60 * 1000,
  },
};

export default nextConfig;
