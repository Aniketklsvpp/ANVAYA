/// <reference types="vite/client" />

declare module "virtual:anvaya-internal-simulator" {
  export function loadInternalSimulator(): Promise<{
    default: React.ComponentType;
  }>;
}

