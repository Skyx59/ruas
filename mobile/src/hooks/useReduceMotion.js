import { useEffect, useState } from 'react';
import { AccessibilityInfo } from 'react-native';

/** `true` bila pengguna menyalakan "kurangi gerakan" di setelan aksesibilitas ponsel. */
export function useReduceMotion() {
  const [reduce, setReduce] = useState(false);
  useEffect(() => {
    let active = true;
    AccessibilityInfo.isReduceMotionEnabled().then(value => active && setReduce(Boolean(value))).catch(() => {});
    const subscription = AccessibilityInfo.addEventListener?.('reduceMotionChanged', value => setReduce(Boolean(value)));
    return () => { active = false; subscription?.remove?.(); };
  }, []);
  return reduce;
}
