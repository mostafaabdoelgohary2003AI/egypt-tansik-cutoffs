import './globals.css';

export const metadata = {
  title: 'تنسيق مصر — أرقام القبول الرسمية',
  description: 'أقل مجموع منشور لكل كلية وجامعة في مصر، 2014–2026، مع اتجاه الكلية وتوقع موسوم.',
};

export default function RootLayout({ children }) {
  return (
    <html lang="ar" dir="rtl">
      <body>{children}</body>
    </html>
  );
}
