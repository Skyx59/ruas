import { Pressable, View } from 'react-native';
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

/**
 * Tab bar tetap ada saat keyboard terbuka. Di Android edge-to-edge, keyboard menutupi tab bar tanpa
 * mengubah ukuran layar. Menyembunyikan tab bar setelah keyboard muncul (keyboardDidShow) justru
 * menggeser seluruh layar turun setinggi tab bar, sehingga field yang sudah digulir ke atas keyboard
 * terdorong kembali ke balik keyboard.
 */
export default function BottomTabBar({ state, navigation }) {
  const insets = useSafeAreaInsets();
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
