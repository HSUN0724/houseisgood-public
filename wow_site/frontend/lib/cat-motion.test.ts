import { readFileSync } from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { expect, test, vi } from "vitest";

/** 在受控 Canvas 與 RAF 上執行實際動畫，避免只測到 React 的 mock。 */
function animationHarness() {
  let nextId = 0;
  const scheduled = new Map<number, (time: number) => void>();
  const loadedAssets: string[] = [];
  const makeCanvas = () => {
    const context = {
      globalAlpha: 1,
      drawImage: vi.fn(), clearRect: vi.fn(), fill: vi.fn(), stroke: vi.fn(),
      save: vi.fn(), restore: vi.fn(), translate: vi.fn(), scale: vi.fn(),
      getImageData: () => ({ data: new Uint8ClampedArray(320 * 400 * 4) }),
      putImageData: vi.fn(),
    };
    return { width: 0, height: 0, getContext: () => context, context };
  };
  class TestImage {
    onload = () => {};
    onerror = () => {};
    url = "";
    set src(value: string) {
      this.url = value;
      loadedAssets.push(value);
      this.onload();
    }
  }

  const source = readFileSync(path.join(process.cwd(), "public/auth-scene/animation.js"), "utf8");
  // 僅移除 ES module 的 export，原始播放／裁格／消失邏輯照常執行。
  const script = source.replace("export function createCatMotion", "function createCatMotion");
  const motion = new vm.Script(`${script}\ncreateCatMotion();`).runInNewContext({
    document: { createElement: makeCanvas },
    Image: TestImage,
    Path2D: class {},
    requestAnimationFrame: (callback: (time: number) => void) => {
      scheduled.set(++nextId, callback);
      return nextId;
    },
    cancelAnimationFrame: (id: number) => { scheduled.delete(id); },
  }) as {
    init: (output: ReturnType<typeof makeCanvas>) => Promise<boolean>;
    play: (options: { onDone?: () => void }) => void;
    reset: () => void;
    frameState: (time: number) => { index: number };
    catOpacity: (progress: number) => number;
    advanceProgress: (time: number) => number;
    motionAt: (progress: number) => { x: number; y: number; scale: number; poseTime: number };
  };
  const output = makeCanvas();
  function tick(time: number) {
    const callbacks = [...scheduled.values()];
    scheduled.clear();
    callbacks.forEach((callback) => callback(time));
  }
  function spriteCalls() {
    return output.context.drawImage.mock.calls.filter((call) => {
      const image = call[0] as { width?: number; height?: number } | undefined;
      return image?.width === 320 && image.height === 400;
    });
  }
  return { motion, output, loadedAssets, scheduled, tick, spriteCalls };
}

test("八格圖集依序循環，每約 100 毫秒換格", () => {
  const { motion } = animationHarness();
  for (let index = 0; index < 16; index++) {
    expect(motion.frameState(index * 0.1 + 0.001).index).toBe(index % 8);
  }
});

test("步態跟隨路徑，三秒行走完成三次循環並深入門內", () => {
  const { motion } = animationHarness();
  expect(motion.advanceProgress(0)).toBe(0);
  expect(motion.advanceProgress(0.5)).toBeCloseTo(0.5);
  expect(motion.advanceProgress(1)).toBe(1);
  const start = motion.motionAt(0);
  const end = motion.motionAt(1);
  expect(end.x - start.x).toBe(90);
  expect(end.y - start.y).toBe(-135);
  expect(end.scale).toBeCloseTo(0.52);
  expect(end.poseTime).toBeCloseTo(3 * 0.8);
});

test("開門第一幀就繪製完整貓咪，不等轉場結束才出現", async () => {
  const { motion, output, loadedAssets, tick, spriteCalls } = animationHarness();
  await motion.init(output);
  expect(loadedAssets).toEqual([
    "/auth-scene/assets/closed-original.png",
    "/auth-scene/assets/success-original.png",
    "/auth-scene/assets/empty-cat-patch.png",
    "/auth-scene/assets/walk-cycle.png",
  ]);
  // 初始化先繪製等待原圖，播放前 Canvas 不會是空白。
  expect(output.context.drawImage).toHaveBeenCalled();
  motion.play({});
  for (const time of [0, 425, 850, 1000]) {
    output.context.drawImage.mockClear();
    tick(time);
    // 每幀只有一個完整姿勢，不能混合兩組腳掌。
    expect(spriteCalls()).toHaveLength(1);
  }
});

test("進門後貓咪不再出現，完成只通知一次，reset 可重新播放", async () => {
  const { motion, output, scheduled, tick, spriteCalls } = animationHarness();
  await motion.init(output);
  const done = vi.fn();
  motion.play({ onDone: done });
  tick(0);
  output.context.drawImage.mockClear();
  tick(4049);
  expect(done).not.toHaveBeenCalled();
  tick(4050);
  expect(spriteCalls()).toHaveLength(0);
  expect(motion.catOpacity(0)).toBe(0);
  expect(done).toHaveBeenCalledOnce();
  expect(scheduled.size).toBe(0);

  motion.reset();
  motion.play({ onDone: done });
  output.context.drawImage.mockClear();
  tick(6000);
  expect(spriteCalls()).toHaveLength(1);
  motion.reset();
  expect(scheduled.size).toBe(0);
  expect(done).toHaveBeenCalledOnce();
});
