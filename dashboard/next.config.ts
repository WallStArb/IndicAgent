import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Dev server only; comma-separated, set in dashboard/.env.local.
  allowedDevOrigins: process.env.DASHBOARD_ALLOWED_DEV_ORIGINS?.split(",") ?? [],
};

export default nextConfig;
