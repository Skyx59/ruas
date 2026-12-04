# Aset RUAS High-Fidelity v3

Sumber: [Figma RUAS v3](https://www.figma.com/design/OuhT7b8hjin2ERRz6mVqwy?node-id=17-211). Aset diunduh melalui hasil design context dan export aset Figma. Tidak ada desain v4, ilustrasi AI, atau perubahan file Figma.

SVG mempertahankan isi dan ukuran root dari sumber. `src/components/V3Icon.js` mengimpor aset lokal melalui Metro SVG transformer; warna dan dimensi SVG tidak ditimpa saat pemanggilan.

Sejak v1.0.0 aplikasi tidak lagi memiliki mode demo, sehingga ilustrasi peta statis v3 dihapus. SVG yang tersisa dipakai untuk penanda kejadian di peta (`markerFlood`, `markerTraffic`, `markerObstacle`, dan tandanya). Ikon antarmuka lain memakai Feather dari `@expo/vector-icons`, mengikuti gaya ikon garis di Figma "RUAS · Final".

Label/nilai di UI tetap komponen native dan data dinamis. Peta memakai komponen native react-native-maps. Font Inter diperoleh dari paket `@expo-google-fonts/inter` dengan empat weight yang digunakan: 400, 500, 600, dan 700.
