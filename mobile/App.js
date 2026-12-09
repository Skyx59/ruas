import { useState } from 'react';
import { StatusBar } from 'expo-status-bar';
import * as SplashScreen from 'expo-splash-screen';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { KeyboardProvider } from 'react-native-keyboard-controller';
import { useFonts } from 'expo-font';
import { Inter_400Regular } from '@expo-google-fonts/inter/400Regular';
import { Inter_500Medium } from '@expo-google-fonts/inter/500Medium';
import { Inter_600SemiBold } from '@expo-google-fonts/inter/600SemiBold';
import { Inter_700Bold } from '@expo-google-fonts/inter/700Bold';
import { AppProvider } from './src/context/AppContext';
import { useAppContext } from './src/hooks/useAppContext';
import RootNavigator from './src/navigation/RootNavigator';
import AnimatedSplash from './src/components/AnimatedSplash';

// Splash native tetap tampil sampai animasi pembuka siap mengambil alih pada bingkai yang sama.
SplashScreen.preventAutoHideAsync().catch(() => {});

function Shell() {
  const { authState } = useAppContext();
  const [splashDone, setSplashDone] = useState(false);
  return <>
    <RootNavigator />
    {!splashDone && <AnimatedSplash ready={authState !== 'restoring'} onFinish={() => setSplashDone(true)} />}
    <StatusBar style="dark" />
  </>;
}

export default function App() {
  const [loaded, error] = useFonts({ Inter_400Regular, Inter_500Medium, Inter_600SemiBold, Inter_700Bold });
  // Bila font gagal dimuat, aplikasi tetap berjalan dengan font sistem.
  if (!loaded && !error) return null;
  return (
    <SafeAreaProvider>
      <KeyboardProvider>
        <AppProvider>
          <Shell />
        </AppProvider>
      </KeyboardProvider>
    </SafeAreaProvider>
  );
}
