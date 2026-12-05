import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  devIndicators: false, // the floating dev badge covers the bottom of the side menu
  output: "standalone", // self-contained server for the Docker image (frontend/Dockerfile)
};

export default nextConfig;
