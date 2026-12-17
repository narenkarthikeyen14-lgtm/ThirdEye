import { useEffect, useRef } from "react";

const CODE_SNIPPETS = [
  "def verify_hash(buf):",
  "sha256.update(chunk)",
  "const frame = cv.read();",
  "if sig == 0xFFD8FFE0:",
  "exiftool -a -u -g1",
  "await scanMetadata(id);",
  "sudo tcpdump -i eth0",
  "return match_score > 0.85",
  "for idx in range(frames):",
  "hashlib.blake2b(raw)",
  "0x00C8E8 :: FRAME_SYNC",
  "grep -rn 'CHAIN_OK'",
  "assert len(digest) == 64",
  "let ptr = mem.slice(0,16);",
  "01101001 10110100 0010",
  "import forensic_cv as fc",
  "verifyChainOfCustody()",
  "0x7F4A 0x9E02 0x3B1C",
  "while (offset < eof) {",
  "python3 triage_node.py",
];

const HEX_CHARS = "0123456789ABCDEF";
const SYMBOLS = "{}[]()<>=/*&|;:_#$+-!?";
const BINARY = "01";

function pickRandomChar(mode) {
  if (mode === "hex") {
    return HEX_CHARS[Math.floor(Math.random() * HEX_CHARS.length)];
  }
  if (mode === "bin") {
    return BINARY[Math.floor(Math.random() * BINARY.length)];
  }
  if (mode === "sym") {
    const pool = HEX_CHARS + SYMBOLS;
    return pool[Math.floor(Math.random() * pool.length)];
  }
  const all = HEX_CHARS + SYMBOLS + BINARY;
  return all[Math.floor(Math.random() * all.length)];
}

function buildColumnStream(length, useSnippet) {
  if (useSnippet) {
    const snippet =
      CODE_SNIPPETS[Math.floor(Math.random() * CODE_SNIPPETS.length)];
    const chars = [];
    for (let i = 0; i < length; i++) {
      const ch = snippet[i % snippet.length];
      chars.push(ch === " " ? pickRandomChar("hex") : ch);
    }
    return chars;
  }

  const modes = ["hex", "bin", "sym", "mix"];
  const mode = modes[Math.floor(Math.random() * modes.length)];
  const chars = [];
  for (let i = 0; i < length; i++) {
    chars.push(pickRandomChar(mode));
  }
  return chars;
}

function createColumns(width, height) {
  const colSpacing = 24;
  const count = Math.max(12, Math.ceil(width / colSpacing));
  const columns = [];

  for (let i = 0; i < count; i++) {
    const depthRoll = Math.random();
    // 0: distant dim, 1: mid blue-grey, 2: closer cyan/ice-blue
    const depth = depthRoll < 0.42 ? 0 : depthRoll < 0.78 ? 1 : 2;
    const fontSize = depth === 0 ? 11 : depth === 1 ? 12.5 : 14;
    const lineHeight = fontSize * 1.42;
    const tailLength =
      depth === 0
        ? 14 + Math.floor(Math.random() * 10)
        : depth === 1
          ? 16 + Math.floor(Math.random() * 12)
          : 18 + Math.floor(Math.random() * 14);
    const speed =
      depth === 0
        ? 26 + Math.random() * 24
        : depth === 1
          ? 44 + Math.random() * 34
          : 68 + Math.random() * 44;

    const useSnippet = Math.random() < 0.45;
    const x = i * colSpacing + (Math.random() * 6 - 3);
    const totalSpan = height + tailLength * lineHeight;
    const y = Math.random() * totalSpan - lineHeight * 2;

    columns.push({
      x,
      y,
      depth,
      fontSize,
      lineHeight,
      tailLength,
      speed,
      useSnippet,
      chars: buildColumnStream(tailLength + 8, useSnippet),
      mutateAccumulator: Math.random() * 0.4,
      mutateInterval: 0.14 + Math.random() * 0.28,
      sparkIndex: Math.floor(Math.random() * tailLength),
    });
  }

  columns.sort((a, b) => a.depth - b.depth);
  return columns;
}

/**
 * Full-screen HTML Canvas cybersecurity code stream background.
 * Renders multi-depth falling programming, hexadecimal, binary, and symbol
 * columns with subtle horizontal scanning lines behind the login card.
 */
export default function CyberBackdrop() {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;

    const ctx = canvas.getContext("2d");
    if (!ctx) return undefined;

    const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    let reduceMotion = motionQuery.matches;

    let width = window.innerWidth;
    let height = window.innerHeight;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);
    let columns = [];
    let scanY = height * 0.25;
    let scanYSecondary = height * 0.72;

    let animationFrameId = null;
    let lastTimestamp = 0;

    const configureCanvas = () => {
      width = window.innerWidth;
      height = window.innerHeight;
      dpr = Math.min(window.devicePixelRatio || 1, 2);

      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      columns = createColumns(width, height);
    };

    const drawFrame = (dt) => {
      // Clear cleanly to pure midnight-black base
      ctx.fillStyle = "#050608";
      ctx.fillRect(0, 0, width, height);

      // Subtle architectural grid on canvas so layering stays unified
      ctx.strokeStyle = "rgba(110, 150, 180, 0.045)";
      ctx.lineWidth = 1;
      const gridSize = 48;
      ctx.beginPath();
      for (let gx = 0; gx <= width; gx += gridSize) {
        ctx.moveTo(gx + 0.5, 0);
        ctx.lineTo(gx + 0.5, height);
      }
      for (let gy = 0; gy <= height; gy += gridSize) {
        ctx.moveTo(0, gy + 0.5);
        ctx.lineTo(width, gy + 0.5);
      }
      ctx.stroke();

      ctx.textBaseline = "top";
      ctx.textAlign = "center";

      let activeDepth = -1;
      for (let i = 0; i < columns.length; i++) {
        const col = columns[i];

        if (col.depth !== activeDepth) {
          activeDepth = col.depth;
          ctx.font = `500 ${col.fontSize}px "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace`;
        }

        if (dt > 0) {
          col.y += col.speed * dt;
          col.mutateAccumulator += dt;

          if (col.mutateAccumulator >= col.mutateInterval) {
            col.mutateAccumulator = 0;
            const idx = Math.floor(Math.random() * col.chars.length);
            col.chars[idx] = pickRandomChar(col.useSnippet ? "mix" : "hex");
            if (Math.random() < 0.25) {
              col.sparkIndex = Math.floor(Math.random() * col.tailLength);
            }
          }

          if (col.y - col.tailLength * col.lineHeight > height) {
            col.y = -col.lineHeight * 2;
            if (Math.random() < 0.35) {
              col.chars = buildColumnStream(col.tailLength + 8, col.useSnippet);
            }
          }
        }

        for (let k = 0; k < col.tailLength; k++) {
          const charY = col.y - k * col.lineHeight;
          if (charY < -col.lineHeight || charY > height) continue;

          // Fade smoothly from head (k=0) to tail (k=tailLength-1)
          const progress = 1 - k / col.tailLength;
          const fade = progress * progress;

          const char = col.chars[(k + i) % col.chars.length];

          if (k === 0) {
            // Leading glyph in crisp muted cyan / ice-blue
            const headAlpha =
              col.depth === 2 ? 0.72 : col.depth === 1 ? 0.52 : 0.34;
            ctx.fillStyle =
              col.depth === 2
                ? `rgba(180, 238, 250, ${headAlpha})`
                : `rgba(0, 200, 232, ${headAlpha})`;
          } else if (k === col.sparkIndex && col.depth >= 1) {
            // Occasional subtle spark glyph inside stream
            ctx.fillStyle = `rgba(130, 224, 245, ${0.46 * fade + 0.14})`;
          } else if (col.depth === 2) {
            ctx.fillStyle = `rgba(0, 200, 232, ${0.42 * fade})`;
          } else if (col.depth === 1) {
            ctx.fillStyle = `rgba(92, 148, 196, ${0.34 * fade})`;
          } else {
            ctx.fillStyle = `rgba(110, 140, 168, ${0.24 * fade})`;
          }

          ctx.fillText(char, col.x, charY);
        }
      }

      // Subtle horizontal digital scanning lines
      if (dt > 0) {
        scanY = (scanY + 38 * dt) % (height + 80);
        scanYSecondary = (scanYSecondary + 22 * dt) % (height + 80);
      }

      const drawScanBeam = (beamY, alpha) => {
        const yPos = beamY - 40;
        const grad = ctx.createLinearGradient(0, yPos - 26, 0, yPos + 2);
        grad.addColorStop(0, "rgba(0, 200, 232, 0)");
        grad.addColorStop(0.85, `rgba(0, 200, 232, ${alpha * 0.35})`);
        grad.addColorStop(1, `rgba(0, 200, 232, ${alpha})`);
        ctx.fillStyle = grad;
        ctx.fillRect(0, yPos - 26, width, 28);

        ctx.fillStyle = `rgba(0, 200, 232, ${alpha * 1.4})`;
        ctx.fillRect(0, yPos, width, 1);
      };

      drawScanBeam(scanY, 0.12);
      drawScanBeam(scanYSecondary, 0.07);
    };

    const stopLoop = () => {
      if (animationFrameId !== null) {
        window.cancelAnimationFrame(animationFrameId);
        animationFrameId = null;
      }
    };

    const tick = (timestamp) => {
      if (document.hidden || reduceMotion) {
        stopLoop();
        return;
      }

      if (!lastTimestamp) {
        lastTimestamp = timestamp;
      }
      const dt = Math.min((timestamp - lastTimestamp) / 1000, 0.05);
      lastTimestamp = timestamp;

      drawFrame(dt);
      animationFrameId = window.requestAnimationFrame(tick);
    };

    const startLoop = () => {
      stopLoop();
      lastTimestamp = 0;

      if (reduceMotion) {
        drawFrame(0);
        return;
      }

      if (!document.hidden) {
        drawFrame(0);
        animationFrameId = window.requestAnimationFrame(tick);
      }
    };

    const handleResize = () => {
      configureCanvas();
      if (reduceMotion) {
        drawFrame(0);
      }
    };

    const handleVisibilityChange = () => {
      if (document.hidden) {
        stopLoop();
      } else {
        startLoop();
      }
    };

    const handleMotionChange = (e) => {
      reduceMotion = e.matches;
      startLoop();
    };

    configureCanvas();
    startLoop();

    window.addEventListener("resize", handleResize);
    document.addEventListener("visibilitychange", handleVisibilityChange);
    motionQuery.addEventListener("change", handleMotionChange);

    return () => {
      stopLoop();
      window.removeEventListener("resize", handleResize);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      motionQuery.removeEventListener("change", handleMotionChange);
    };
  }, []);

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 overflow-hidden bg-[#050608]"
    >
      <canvas ref={canvasRef} className="block h-full w-full" />

      {/* Subtle edge vignette so center login card stays crisply legible */}
      <div
        className="absolute inset-0"
        style={{
          background:
            "radial-gradient(ellipse 58% 66% at 50% 50%, rgba(5, 6, 8, 0.25) 0%, rgba(5, 6, 8, 0.58) 100%)",
        }}
      />

      {/* Subtle corner HUD brackets */}
      <div className="absolute left-4 top-4 h-5 w-5 border-l border-t border-[rgba(110,150,180,0.2)] sm:left-6 sm:top-6" />
      <div className="absolute right-4 top-4 h-5 w-5 border-r border-t border-[rgba(110,150,180,0.2)] sm:right-6 sm:top-6" />
      <div className="absolute bottom-4 left-4 h-5 w-5 border-b border-l border-[rgba(110,150,180,0.2)] sm:bottom-6 sm:left-6" />
      <div className="absolute bottom-4 right-4 h-5 w-5 border-b border-r border-[rgba(110,150,180,0.2)] sm:bottom-6 sm:right-6" />
    </div>
  );
}
