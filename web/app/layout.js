import localFont from 'next/font/local';
import './globals.css';

// Bank Al-Riyadh typeface, self-hosted (no external CDN)
const rb = localFont({
  src: [
    { path: '../fonts/RB-Light.woff2', weight: '300', style: 'normal' },
    { path: '../fonts/RB-Regular.woff2', weight: '400', style: 'normal' },
    { path: '../fonts/RB-Bold.woff2', weight: '700', style: 'normal' },
  ],
  variable: '--font-rb',
  display: 'swap',
  fallback: ['Segoe UI', 'Noto Sans Arabic', 'Tahoma', 'system-ui', 'sans-serif'],
});

export const metadata = {
  title: 'تنسيق مصر — أرقام القبول الرسمية',
  description: 'أقل مجموع منشور لكل كلية وجامعة في مصر، 2014–2026، مع اتجاه الكلية وتوقع موسوم.',
};

export default function RootLayout({ children }) {
  return (
    <html lang="ar" dir="rtl" className={rb.variable}>
      <body>{children}</body>
    </html>
  );
}
