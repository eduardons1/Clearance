import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The Docker build sets NEXT_STANDALONE. Standalone output creates symlinks, which
  // Windows refuses without Developer Mode, so local builds keep the default output.
  output: process.env.NEXT_STANDALONE ? "standalone" : undefined,
};

export default nextConfig;
