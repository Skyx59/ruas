import { useEffect, useRef } from 'react';
import { Animated, Easing } from 'react-native';
import { useReduceMotion } from '../hooks/useReduceMotion';

// Gerak antarmuka RUAS: singkat (150–300 ms), hanya opacity/transform (native driver), dan
// dimatikan bila pengguna menyalakan "kurangi gerakan". Dipakai untuk menandai perubahan keadaan
// (data muncul, galat, layanan mitra mati, berhasil), bukan sebagai hiasan.
export const MOTION = { enter: 220, shake: 260, pulse: 750 };

/** Muncul dengan memudar dan bergeser sedikit dari atas saat komponen dipasang. */
export function useEntrance(distance = 8) {
  const reduce = useReduceMotion();
  const value = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    if (reduce) { value.setValue(1); return; }
    Animated.timing(value, { toValue: 1, duration: MOTION.enter, easing: Easing.out(Easing.cubic), useNativeDriver: true }).start();
  }, [reduce, value]);
  return { opacity: value, transform: [{ translateY: value.interpolate({ inputRange: [0, 1], outputRange: [-distance, 0] }) }] };
}

/** Getar horizontal singkat setiap kali `trigger` berganti ke nilai yang terisi (mis. pesan galat baru). */
export function useShake(trigger, enabled = true) {
  const reduce = useReduceMotion();
  const offset = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    if (!trigger || !enabled || reduce) return;
    const step = toValue => Animated.timing(offset, { toValue, duration: MOTION.shake / 5, easing: Easing.linear, useNativeDriver: true });
    Animated.sequence([step(-6), step(6), step(-4), step(4), step(0)]).start();
  }, [trigger, enabled, reduce, offset]);
  return { transform: [{ translateX: offset }] };
}

/** Membesar dari 0,6 ke 1 dengan sedikit pantulan, untuk tanda berhasil. */
export function usePop(trigger) {
  const reduce = useReduceMotion();
  const scale = useRef(new Animated.Value(1)).current;
  useEffect(() => {
    if (!trigger || reduce) { scale.setValue(1); return; }
    scale.setValue(0.6);
    Animated.spring(scale, { toValue: 1, friction: 5, tension: 160, useNativeDriver: true }).start();
  }, [trigger, reduce, scale]);
  return { transform: [{ scale }] };
}

/** Berdenyut pelan (opacity 1 ↔ 0,55) selama `active`, untuk blok yang sedang memuat. */
export function usePulse(active = true) {
  const reduce = useReduceMotion();
  const value = useRef(new Animated.Value(1)).current;
  useEffect(() => {
    if (!active || reduce) { value.setValue(1); return undefined; }
    const half = toValue => Animated.timing(value, { toValue, duration: MOTION.pulse, easing: Easing.inOut(Easing.quad), useNativeDriver: true });
    const loop = Animated.loop(Animated.sequence([half(0.55), half(1)]));
    loop.start();
    return () => loop.stop();
  }, [active, reduce, value]);
  return { opacity: value };
}
