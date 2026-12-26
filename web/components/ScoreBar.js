export default function ScoreBar({ score, considered, qualified }) {
  const pct = considered ? Math.round((qualified / considered) * 100) : 0;
  return (
    <div>
      <div className="bar" aria-label="موضع المجموع بين حدود القبول">
        <div className="fill" style={{ width: `${pct}%` }} />
        <div className="mark" style={{ right: `${pct}%` }} />
        <div className="lbl">
          مجموعك يسبق {qualified} من {considered} كلية ({pct}%)
        </div>
      </div>
      <p className="small" style={{ marginTop: 6 }}>
        الشريط بيمثل كل حدود القبول المنشورة للسنة دي؛ العلامة الصفراء هي موضع مجموعك بينها.
      </p>
    </div>
  );
}
