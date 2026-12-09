import { useEffect, useRef } from 'react';
import { AccessibilityInfo, Animated, Easing, StyleSheet } from 'react-native';
import * as SplashScreen from 'expo-splash-screen';
import { theme } from '../theme';
import Logo from './Logo';

// Splash native (app.json, plugin expo-splash-screen) menampilkan logo diam di tengah layar.
// Komponen ini mulai dari bingkai yang sama, lalu: logo memantul naik, garis rute kuning
// (huruf R) tergambar dari titik awal lewat titik singgah ke tujuan; cincin singgah dan titik
// tujuan berdenyut saat dilewati garis (lihat Logo.js); nama dan slogan muncul, lalu layar memudar.
const LOGO_SIZE = 94; // ukuran kotak logo di splash native (imageWidth 120 x 800/1024)
const DURATION = { pop: 420, trace: 650, text: 380, hold: 250, fade: 300 };

export default function AnimatedSplash({ ready, onFinish }) {
  const lift = useRef(new Animated.Value(0)).current;
  const trace = useRef(new Animated.Value(0)).current;
  const text = useRef(new Animated.Value(0)).current;
  const fade = useRef(new Animated.Value(1)).current;
  const intro = useRef(null);

  useEffect(() => {
    let cancelled = false;
    AccessibilityInfo.isReduceMotionEnabled().catch(() => false).then(reduce => {
      if (cancelled) return;
      if (reduce) {
        lift.setValue(1); trace.setValue(1); text.setValue(1);
        intro.current = Promise.resolve();
        return;
      }
      intro.current = new Promise(resolve => {
        Animated.sequence([
          Animated.spring(lift, { toValue: 1, friction: 6, tension: 70, useNativeDriver: true }),
          Animated.parallel([
            Animated.timing(trace, { toValue: 1, duration: DURATION.trace, easing: Easing.inOut(Easing.cubic), useNativeDriver: false }),
            Animated.timing(text, { toValue: 1, duration: DURATION.text, delay: 150, easing: Easing.out(Easing.cubic), useNativeDriver: true }),
          ]),
          Animated.delay(DURATION.hold),
        ]).start(() => resolve());
      });
    });
    return () => { cancelled = true; };
  }, [lift, trace, text]);

  // Memudar setelah animasi selesai dan sesi tersimpan sudah diperiksa.
  useEffect(() => {
    if (!ready) return undefined;
    let cancelled = false;
    const wait = () => (intro.current ? intro.current : new Promise(resolve => setTimeout(resolve, 50)).then(wait));
    wait().then(() => {
      if (!cancelled) Animated.timing(fade, { toValue: 0, duration: DURATION.fade, useNativeDriver: true }).start(() => onFinish?.());
    });
    return () => { cancelled = true; };
  }, [ready, fade, onFinish]);

  const translateY = lift.interpolate({ inputRange: [0, 1], outputRange: [0, -40] });
  const scale = lift.interpolate({ inputRange: [0, 0.5, 1], outputRange: [1, 1.12, 1] });
  return <Animated.View style={[StyleSheet.absoluteFill, styles.container, { opacity: fade }]} onLayout={() => SplashScreen.hideAsync().catch(() => {})}
    accessibilityRole="image" accessibilityLabel="RUAS, kenali jalan, tentukan arah">
    <Animated.View style={{ transform: [{ translateY }, { scale }] }}><Logo size={LOGO_SIZE} trace={trace} /></Animated.View>
    <Animated.Text style={[styles.title, { opacity: text, transform: [{ translateY: text.interpolate({ inputRange: [0, 1], outputRange: [12, -24] }) }] }]}>RUAS</Animated.Text>
    <Animated.Text style={[styles.tagline, { opacity: text, transform: [{ translateY: text.interpolate({ inputRange: [0, 1], outputRange: [12, -20] }) }] }]}>Kenali jalan, tentukan arah.</Animated.Text>
  </Animated.View>;
}

const styles = StyleSheet.create({
  container: { backgroundColor: theme.colors.background, alignItems: 'center', justifyContent: 'center', zIndex: 10 },
  title: { marginTop: 18, fontFamily: theme.fonts.bold, fontSize: 30, letterSpacing: 4, color: theme.colors.dark },
  tagline: { marginTop: 4, fontFamily: theme.fonts.regular, fontSize: 13, color: theme.colors.muted },
});
