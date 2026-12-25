"use client";
import { useEffect, useRef } from "react";

// 배경 애니메이션: 화면 가운데(업로드 칸 뒤)에서 도는 빨간 레이더.
// 동심원 + 십자선 위로 빔이 돌고, 빔이 지나간 자리에 AirDrop 처럼 탐지 배지가 튀어나왔다 사라지며,
// 가운데서 신호 파동이 주기적으로 퍼진다. 내용 뒤에 깔리고(pointer-events 없음),
// 움직임 줄이기 설정이면 멈춘 레이더 한 장만 그린다.

const INK = "255, 69, 58";       // 레이더 색 (Apple systemRed, 검정 배경 위)
const RING_GAP = 110;             // 동심원 간격(px)
const SWEEP_MS = 4200;            // 빔 한 바퀴 시간
const SWEEP_WIDTH = Math.PI / 3;  // 빔 꼬리 각도
const PING_MS = 1800;             // 신호 파동 간격
const PING_LIFE_MS = 4600;        // 파동 하나가 퍼져서 사라지는 시간 (2~3개가 겹쳐 보임)
const BLIPS = 6;                  // 동시에 기다리는 탐지 대상 수
const BLIP_LIFE_MS = 3600;        // 배지가 떠 있는 시간 (빔 한 바퀴보다 짧게)
const SLOW_SPEED = 0.35;          // 분석 중(slow)일 때 레이더 전체 속도 배율
const SPEED_EASE_MS = 900;        // 속도가 바뀔 때 부드럽게 따라가는 시간
const AVATAR_R = 26;              // 배지 반지름
// 배지 사진: Unsplash 무료 사진을 96×96 으로 받아 둔 것 (public/radar/CREDITS.md)
const PHOTOS = [
  { label: "옥외 광고", file: "outdoor.jpg" },
  { label: "배너 광고", file: "banner.jpg" },
  { label: "SNS 이미지", file: "sns.jpg" },
  { label: "포스터", file: "poster.jpg" },
  { label: "상세페이지", file: "detail.jpg" },
  { label: "카드뉴스", file: "cardnews.jpg" },
  { label: "썸네일", file: "thumbnail.jpg" },
];
const FONT = '-apple-system, BlinkMacSystemFont, "SF Pro Text", "Pretendard Variable", Pretendard, sans-serif';

type Photo = (typeof PHOTOS)[number];
type View = { width: number; height: number; maxR: number };
type Blip = { a: number; x: number; y: number; lit: number; photo: Photo };

const TAU = Math.PI * 2;
const rand = (a: number, b: number) => a + Math.random() * (b - a);

// 화면 안, 업로드 원·위쪽 문구와 다른 배지에 겹치지 않는 자리를 고른다
function newBlip(view: View, others: Blip[]): Blip {
  const { width, height, maxR } = view;
  const cx = width / 2;
  const cy = height / 2;
  for (let i = 0; i < 20; i += 1) {
    const a = rand(0, TAU);
    const d = rand(RING_GAP + 60, maxR * 0.8);
    const x = cx + Math.cos(a) * d;
    const y = cy + Math.sin(a) * d;
    if (x < 50 || x > width - 50 || y < 50 || y > height - 50) continue;
    if (y < cy - 120 && Math.abs(x - cx) < 470) continue;      // SOS · 큰 문구 자리
    // 가운데 진행 목록(폭 480) · 그 아래 안내 문구와 '다른 이미지 올리기' 버튼 자리 (배지 반지름·글씨 여유 포함)
    if (y > cy - 170 && y < cy + 340 && Math.abs(x - cx) < 300) continue;
    if (others.some((o) => Math.hypot(o.x - x, o.y - y) < 110)) continue;
    const free = PHOTOS.filter((p) => !others.some((o) => o.photo === p));   // 같은 사진이 동시에 뜨지 않게
    const pool = free.length ? free : PHOTOS;
    return { a, x, y, lit: -Infinity, photo: pool[Math.floor(Math.random() * pool.length)] };
  }
  return { a: rand(0, TAU), x: -999, y: -999, lit: -Infinity, photo: PHOTOS[0] };   // 자리가 없으면 화면 밖에 둔다
}

// 살짝 튕기며 커지는 곡선 (애플 스프링 느낌)
const easeOutQuint = (t: number) => 1 - (1 - t) ** 5;
const backOut = (t: number) => 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2;

// 사진 아이콘 (SF Symbols 'photo' 느낌): 둥근 사각형 + 산 + 해
function photoGlyph(ctx: CanvasRenderingContext2D, s: number, alpha: number) {
  ctx.strokeStyle = `rgba(245, 245, 247, ${alpha})`;
  ctx.fillStyle = `rgba(245, 245, 247, ${alpha})`;
  ctx.lineWidth = 1.6;
  ctx.lineJoin = "round";
  ctx.beginPath();
  ctx.roundRect(-s, -s * 0.75, s * 2, s * 1.5, s * 0.3);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(-s * 0.7, s * 0.45);
  ctx.lineTo(-s * 0.2, -s * 0.1);
  ctx.lineTo(s * 0.15, s * 0.25);
  ctx.lineTo(s * 0.4, s * 0.02);
  ctx.lineTo(s * 0.75, s * 0.45);
  ctx.closePath();
  ctx.fill();
  ctx.beginPath();
  ctx.arc(s * 0.45, -s * 0.35, s * 0.17, 0, TAU);
  ctx.fill();
}

// 탐지 배지: AirDrop 의 주변 기기처럼 동그란 사진이 튀어나오고, 오른쪽 위에 빨간 느낌표 배지, 아래에 이름
function drawBlip(ctx: CanvasRenderingContext2D, x: number, y: number, age: number, label: string, img?: HTMLImageElement) {
  const t = age / BLIP_LIFE_MS;
  const scale = Math.max(0, backOut(Math.min(1, age / 480)));
  const alpha = t < 0.7 ? Math.min(1, age / 200) : Math.max(0, 1 - ((t - 0.7) / 0.3) ** 1.5);
  if (scale <= 0 || alpha <= 0) return;
  const R = AVATAR_R;

  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale, scale);

  // 아바타: 애플 다크 그레이 그라데이션 + 얇은 테두리 + 그림자
  ctx.shadowColor = `rgba(0, 0, 0, ${0.6 * alpha})`;
  ctx.shadowBlur = 18;
  ctx.shadowOffsetY = 6;
  const g = ctx.createLinearGradient(0, -R, 0, R);
  g.addColorStop(0, `rgba(72, 72, 74, ${alpha})`);
  g.addColorStop(1, `rgba(28, 28, 30, ${alpha})`);
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.arc(0, 0, R, 0, TAU);
  ctx.fill();
  ctx.shadowColor = "transparent";
  ctx.lineWidth = 1;
  ctx.strokeStyle = `rgba(255, 255, 255, ${0.18 * alpha})`;
  ctx.stroke();
  if (img && img.complete && img.naturalWidth > 0) {
    // 사진을 원 안에 잘라 넣는다
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.beginPath();
    ctx.arc(0, 0, R - 0.5, 0, TAU);
    ctx.clip();
    ctx.drawImage(img, -R, -R, R * 2, R * 2);
    ctx.restore();
    ctx.strokeStyle = `rgba(255, 255, 255, ${0.25 * alpha})`;
    ctx.beginPath();
    ctx.arc(0, 0, R, 0, TAU);
    ctx.stroke();
  } else {
    photoGlyph(ctx, R * 0.42, alpha);   // 사진을 못 불러오면 사진 아이콘
  }

  // 빨간 느낌표 배지 (알림 배지 위치)
  const bx = R * 0.72;
  const by = -R * 0.72;
  const br = 8.5;
  ctx.fillStyle = `rgba(0, 0, 0, ${alpha})`;
  ctx.beginPath();
  ctx.arc(bx, by, br + 2, 0, TAU);
  ctx.fill();
  ctx.fillStyle = `rgba(${INK}, ${alpha})`;
  ctx.beginPath();
  ctx.arc(bx, by, br, 0, TAU);
  ctx.fill();
  ctx.fillStyle = `rgba(255, 255, 255, ${alpha})`;
  ctx.font = `700 12px ${FONT}`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("!", bx, by + 0.5);

  // 이름
  ctx.font = `500 12px ${FONT}`;
  ctx.textBaseline = "top";
  ctx.fillStyle = `rgba(245, 245, 247, ${0.85 * alpha})`;
  ctx.fillText(label, 0, R + 8);
  ctx.restore();
}

export default function RadarBackground({ slow = false }: { slow?: boolean }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const slowRef = useRef(slow);
  useEffect(() => {
    slowRef.current = slow;   // 레이더를 다시 시작하지 않고 다음 프레임부터 반영
  }, [slow]);

  useEffect(() => {
    const canvas = canvasRef.current!;
    const ctx = canvas.getContext("2d")!;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    let width = 0;
    let height = 0;
    let maxR = 0;
    let blips: Blip[] = [];
    let prevAngle = 0;
    const view = { width: 0, height: 0, maxR: 0 };
    const images = new Map<Photo, HTMLImageElement>(PHOTOS.map((p) => {
      const img = new Image();
      img.src = `/radar/${p.file}`;
      return [p, img];
    }));
    const start = performance.now();
    // 레이더 시계: 실제 시간 대신 속도 배율을 곱해 흐르는 시간 (분석 중엔 느리게)
    let clock = 0;
    let speed = slowRef.current ? SLOW_SPEED : 1;
    let last = start;

    const resize = () => {
      const dpr = window.devicePixelRatio || 1;
      width = window.innerWidth;
      height = window.innerHeight;
      maxR = Math.hypot(width, height) / 2;
      canvas.width = width * dpr;
      canvas.height = height * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      Object.assign(view, { width, height, maxR });
      blips = [];
      for (let i = 0; i < BLIPS; i += 1) blips.push(newBlip(view, blips));
      if (still) draw(start);
    };

    const draw = (now: number) => {
      const cx = width / 2;
      const cy = height / 2;
      const dt = Math.min(100, Math.max(0, now - last));   // 탭이 쉬다 돌아와도 한 번에 튀지 않게
      last = now;
      const target = slowRef.current ? SLOW_SPEED : 1;
      speed += (target - speed) * Math.min(1, dt / SPEED_EASE_MS);
      clock += dt * speed;
      const t = clock;
      const angle = ((t / SWEEP_MS) * TAU) % TAU;
      ctx.clearRect(0, 0, width, height);

      // 동심원 · 십자선: 얇게, 바깥으로 갈수록 옅어지고 살짝 번지게
      ctx.save();
      ctx.lineWidth = 0.75;
      for (let r = RING_GAP; r < maxR; r += RING_GAP) {
        const fade = Math.max(0, 1 - r / (maxR * 0.95)) ** 1.3;
        ctx.strokeStyle = `rgba(${INK}, ${0.16 * fade})`;
        ctx.shadowColor = `rgba(${INK}, ${0.35 * fade})`;
        ctx.shadowBlur = 6;
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, TAU);
        ctx.stroke();
      }
      ctx.shadowBlur = 0;
      const cross = ctx.createRadialGradient(cx, cy, RING_GAP, cx, cy, maxR * 0.9);
      cross.addColorStop(0, `rgba(${INK}, 0.06)`);
      cross.addColorStop(1, `rgba(${INK}, 0)`);
      ctx.strokeStyle = cross;
      ctx.beginPath();
      ctx.moveTo(cx - maxR, cy);
      ctx.lineTo(cx + maxR, cy);
      ctx.moveTo(cx, cy - maxR);
      ctx.lineTo(cx, cy + maxR);
      ctx.stroke();
      ctx.restore();

      if (still) return;

      // 신호 파동 (애플식): 업로드 원 테두리에서 시작해 빠르게 퍼지다 부드럽게 느려지고,
      // 선이 가늘어지며 옅어진다. 살짝 번지는 빛을 같이 그려 딱딱한 선이 아니라 빛의 고리처럼 보이게.
      const r0 = RING_GAP;
      const reach = Math.min(maxR, Math.max(width, height) * 0.6) - r0;
      for (let k = Math.floor((t - PING_LIFE_MS) / PING_MS) + 1; k * PING_MS <= t; k += 1) {
        const p = (t - k * PING_MS) / PING_LIFE_MS;
        if (p < 0 || p > 1) continue;
        const r = r0 + reach * easeOutQuint(p);
        const a = Math.min(1, p / 0.06) * (1 - p) ** 2.2;
        ctx.save();
        ctx.shadowColor = `rgba(${INK}, ${0.6 * a})`;
        ctx.shadowBlur = 16;
        ctx.lineWidth = 0.6 + 2.4 * (1 - p);
        ctx.strokeStyle = `rgba(${INK}, ${0.5 * a})`;
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, TAU);
        ctx.stroke();
        ctx.restore();
      }

      // 빔 (꼬리가 옅어지는 부채꼴 + 앞쪽 선)
      const g = ctx.createConicGradient(angle - SWEEP_WIDTH, cx, cy);
      const w = SWEEP_WIDTH / TAU;
      g.addColorStop(0, `rgba(${INK}, 0)`);
      g.addColorStop(w, `rgba(${INK}, 0.22)`);
      g.addColorStop(Math.min(1, w + 0.0005), `rgba(${INK}, 0)`);
      g.addColorStop(1, `rgba(${INK}, 0)`);
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(cx, cy, maxR, 0, TAU);
      ctx.fill();
      ctx.lineWidth = 1;
      ctx.strokeStyle = `rgba(${INK}, 0.55)`;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(angle) * maxR, cy + Math.sin(angle) * maxR);
      ctx.stroke();

      // 탐지 배지: 빔이 지나가면 튀어나왔다가 사라지고, 다 사라지면 다른 자리로
      const passed = (a: number) => {
        const d = (angle - a + TAU) % TAU;
        const step = (angle - prevAngle + TAU) % TAU;
        return d <= step;
      };
      // 한 자리씩 바로 바꿔 넣어야 같은 프레임에 둘이 사라져도 같은 사진이 겹치지 않는다
      for (let i = 0; i < blips.length; i += 1) {
        const b = blips[i];
        if (b.lit === -Infinity && passed(b.a)) b.lit = t;
        const age = t - b.lit;
        if (age > BLIP_LIFE_MS) {
          blips[i] = newBlip(view, blips.filter((_, j) => j !== i));
          continue;
        }
        if (age >= 0) drawBlip(ctx, b.x, b.y, age, b.photo.label, images.get(b.photo));
      }
      prevAngle = angle;
    };

    resize();
    window.addEventListener("resize", resize);
    if (!still) {
      const frame = (now: number) => {
        draw(now);
        raf = requestAnimationFrame(frame);
      };
      raf = requestAnimationFrame(frame);
    }

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
    };
  }, []);

  return <canvas ref={canvasRef} className="radar-background" aria-hidden="true" />;
}
