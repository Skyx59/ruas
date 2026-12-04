import { useEffect, useState } from 'react';
import { Keyboard, Pressable, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppText, Icon } from '../components/ui';
import { theme } from '../theme';

const items = {
  Home: ['Home', 'home'],
  Peta: ['Peta', 'map'],
  Lapor: ['Lapor', 'edit-3'],
  RuteSaya: ['Rute Saya', 'git-merge'],
  Profil: ['Profil', 'user'],
};

export default function BottomTabBar({ state, navigation }) {
  const insets = useSafeAreaInsets();
  const [keyboardVisible, setKeyboardVisible] = useState(false);
  useEffect(() => {
    const show = Keyboard.addListener('keyboardDidShow', () => setKeyboardVisible(true));
    const hide = Keyboard.addListener('keyboardDidHide', () => setKeyboardVisible(false));
    return () => { show.remove(); hide.remove(); };
  }, []);
  if (keyboardVisible) return null;
  return <View style={{ flexDirection: 'row', backgroundColor: theme.colors.surface, borderTopWidth: 1, borderTopColor: theme.colors.border, paddingTop: 8, paddingBottom: Math.max(insets.bottom, 8), minHeight: 65 + insets.bottom }}>
    {state.routes.map((route, index) => {
      const focused = state.index === index;
      const [label, icon] = items[route.name];
      function press() {
        const event = navigation.emit({ type: 'tabPress', target: route.key, canPreventDefault: true });
        if (!focused && !event.defaultPrevented) navigation.navigate(route.name);
      }
      return <Pressable key={route.key} accessibilityRole="tab" accessibilityLabel={label} accessibilityState={{ selected: focused }} onPress={press} style={{ flex: 1, alignItems: 'center', gap: 4 }}>
        <View style={{ width: 56, height: 32, borderRadius: 16, alignItems: 'center', justifyContent: 'center', backgroundColor: focused ? theme.colors.soft : 'transparent' }}><Icon name={icon} size={20} color={focused ? theme.colors.primary : theme.colors.muted} /></View>
        <AppText variant={focused ? 'tinyStrong' : 'tiny'} color={focused ? theme.colors.primary : theme.colors.muted}>{label}</AppText>
      </Pressable>;
    })}
  </View>;
}
