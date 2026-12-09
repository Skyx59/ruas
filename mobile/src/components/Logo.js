import { Animated } from 'react-native';
import Svg, { Circle, Defs, G, LinearGradient, Path, Rect, Stop } from 'react-native-svg';

// Logo RUAS: kotak membulat bergradasi biru dengan huruf R yang ditarik sebagai satu rute,
// dari titik awal (kiri bawah) lewat titik singgah di cekungan R ke titik tujuan (kanan bawah).
// Titik singgah berupa cincin, mengikuti konvensi peta transit. Ikon aplikasi dan splash native
// (assets/icon.png, assets/splash-icon.png, dll.) dibuat dari geometri yang sama.
export const ROUTE_PATH = 'M6 19 V3 H12.5 a4 4 0 0 1 0 8 H11 L18 19';
const STEM = 16;
const TOP = 6.5;
const BOWL = Math.PI * 4 + 1.5; // lengkung + ruas datar menuju titik singgah
const LEG = Math.hypot(18 - 11, 19 - 11);
export const ROUTE_LENGTH = STEM + TOP + BOWL + LEG;
/** Posisi titik singgah sepanjang rute (0–1), untuk menyelaraskan denyut cincin dengan garis trace. */
export const STOP_AT = (STEM + TOP + BOWL) / ROUTE_LENGTH;

export const POINTS = { start: [6, 19], stop: [11, 11], end: [18, 19] };
export const DOT_RADIUS = 2.6;
export const RING = { radius: 2.1, width: 1.6 };
export const STROKE_WIDTH = 2.2;
const GLYPH_SCALE = 0.6;
const GLYPH_OFFSET = (24 - 24 * GLYPH_SCALE) / 2;
// Gradien yang sama dengan kotak, dinyatakan dalam koordinat simbol, supaya isi cincin menyatu
// dengan latar di posisinya dan menutup garis rute yang lewat di bawahnya.
const RECT_IN_GLYPH = [-GLYPH_OFFSET / GLYPH_SCALE, (24 - GLYPH_OFFSET) / GLYPH_SCALE];
const SMALL = 20; // di bawah ukuran ini cincin tidak terbaca, jadi digambar sebagai titik penuh

const AnimatedPath = Animated.createAnimatedComponent(Path);
const AnimatedCircle = Animated.createAnimatedComponent(Circle);

/** Denyut singkat (r → r×peak → r) ketika garis trace mencapai `at`. */
function pulse(trace, at, radius, peak) {
  const before = Math.max(0.001, at - 0.06);
  const after = Math.min(0.999, at + 0.06);
  return trace.interpolate({ inputRange: [0, before, at, after, 1], outputRange: [radius, radius, radius * peak, radius, radius], extrapolate: 'clamp' });
}

/** `trace` (0–1, Animated) menggambar rute kuning dari titik awal ke tujuan, untuk animasi pembuka. */
export default function Logo({ size = 48, trace }) {
  const small = size < SMALL;
  const DotCircle = trace ? AnimatedCircle : Circle;
  const stopRadius = small ? DOT_RADIUS * 0.8 : RING.radius;
  return <Svg width={size} height={size} viewBox="0 0 24 24" accessibilityLabel="Logo RUAS">
    <Defs>
      <LinearGradient id="ruasLogo" x1="0" y1="0" x2="1" y2="1">
        <Stop offset="0" stopColor="#4A63E0" />
        <Stop offset="1" stopColor="#172E62" />
      </LinearGradient>
      <LinearGradient id="ruasLogoGlyph" gradientUnits="userSpaceOnUse" x1={RECT_IN_GLYPH[0]} y1={RECT_IN_GLYPH[0]} x2={RECT_IN_GLYPH[1]} y2={RECT_IN_GLYPH[1]}>
        <Stop offset="0" stopColor="#4A63E0" />
        <Stop offset="1" stopColor="#172E62" />
      </LinearGradient>
    </Defs>
    <Rect width="24" height="24" rx="5.7" fill="url(#ruasLogo)" />
    <G transform={`translate(${GLYPH_OFFSET} ${GLYPH_OFFSET}) scale(${GLYPH_SCALE})`} strokeLinecap="round" strokeLinejoin="round">
      <Path d={ROUTE_PATH} fill="none" stroke="#FFFFFF" strokeWidth={STROKE_WIDTH} />
      {trace && <AnimatedPath d={ROUTE_PATH} fill="none" stroke="#F4C45C" strokeWidth={STROKE_WIDTH} strokeDasharray={`${ROUTE_LENGTH} ${ROUTE_LENGTH}`}
        strokeDashoffset={trace.interpolate({ inputRange: [0, 1], outputRange: [ROUTE_LENGTH, 0] })} />}
      <Circle cx={POINTS.start[0]} cy={POINTS.start[1]} r={DOT_RADIUS} fill="#FFFFFF" />
      <DotCircle cx={POINTS.stop[0]} cy={POINTS.stop[1]} r={trace ? pulse(trace, STOP_AT, stopRadius, 1.3) : stopRadius}
        fill={small ? '#FFFFFF' : 'url(#ruasLogoGlyph)'} stroke={small ? 'none' : '#FFFFFF'} strokeWidth={small ? 0 : RING.width} />
      <DotCircle cx={POINTS.end[0]} cy={POINTS.end[1]} r={trace ? pulse(trace, 0.94, DOT_RADIUS, 1.25) : DOT_RADIUS} fill="#FFFFFF" />
    </G>
  </Svg>;
}
