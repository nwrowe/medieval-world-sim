import { terrainPixels } from "./map-terrain.mjs";
// Compute new fog/discovery terrain off the browser animation thread.
// The only input is the same already-redacted atlas used by the main client.
self.onmessage = ({data:{id,atlas}}) => {
  const result=terrainPixels(atlas);
  self.postMessage({id,...result},[result.rgba.buffer]);
};
