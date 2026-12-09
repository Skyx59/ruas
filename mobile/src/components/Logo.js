import { Animated } from 'react-native';
import Svg, { Circle, Defs, G, LinearGradient, Path, Rect, Stop } from 'react-native-svg';

// Logo RUAS: brand mark Figma "RUAS · Final" (layar Login), yaitu kotak membulat bergradasi biru
// dengan simbol rute putih dari titik asal ke titik tujuan. Ikon aplikasi dan splash native
// (assets/icon.png, assets/splash-icon.png) dibuat dari bentuk yang sama.
export const ROUTE_PATH = 'M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15';
export const ROUTE_LENGTH = 52;
const GLYPH_SCALE = 0.55;
const GLYPH_OFFSET = (24 - 24 * GLYPH_SCALE) / 2;

const AnimatedPath = Animated.createAnimatedComponent(Path);

/** `trace` (0–1, Animated) menggambar garis rute kuning di atas simbol, untuk animasi pembuka. */
export default function Logo({ size = 48, trace }) {
  return <Svg width={size} height={size} viewBox="0 0 24 24" accessibilityLabel="Logo RUAS">
    <Defs>
      <LinearGradient id="ruasLogo" x1="0" y1="0" x2="1" y2="1">
        <Stop offset="0" stopColor="#4A63E0" />
        <Stop offset="1" stopColor="#172E62" />
      </LinearGradient>
    </Defs>
    <Rect width="24" height="24" rx="5.7" fill="url(#ruasLogo)" />
    <G transform={`translate(${GLYPH_OFFSET} ${GLYPH_OFFSET}) scale(${GLYPH_SCALE})`} fill="none" strokeLinecap="round" strokeLinejoin="round">
      <G stroke="#FFFFFF" strokeWidth="2">
        <Circle cx="6" cy="19" r="3" />
        <Path d={ROUTE_PATH} />
        <Circle cx="18" cy="5" r="3" />
      </G>
      {trace && <AnimatedPath d={ROUTE_PATH} stroke="#F4C45C" strokeWidth="2" strokeDasharray={`${ROUTE_LENGTH} ${ROUTE_LENGTH}`}
        strokeDashoffset={trace.interpolate({ inputRange: [0, 1], outputRange: [ROUTE_LENGTH, 0] })} />}
    </G>
  </Svg>;
}
