import { terrainPixels } from "./map-terrain.mjs";
// Compute and encode fog/discovery terrain off the animation thread.
// Only already-redacted terrain is supplied; the PNG remains a data URL.
self.onmessage = async ({data:{id,atlas}}) => {
  const result=terrainPixels(atlas);
  if (typeof OffscreenCanvas !== "undefined" && typeof FileReaderSync !== "undefined") {
    try {
      const canvas = new OffscreenCanvas(result.width, result.height);
      const ctx = canvas.getContext("2d");
      ctx.putImageData(new ImageData(result.rgba,result.width,result.height),0,0);
      const blob = await canvas.convertToBlob({type:"image/png"});
      const url = new FileReaderSync().readAsDataURL(blob);
      self.postMessage({id,url});
      return;
    } catch { /* Use the existing raw-pixel fallback. */ }
  }
  self.postMessage({id,...result},[result.rgba.buffer]);
};
