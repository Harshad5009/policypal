export default function Citations({ items, onOpen }) {
  return (
    <div className="cites">
      {items.map((c, i) => (
        <button type="button" key={i} title={c.quote} onClick={() => onOpen(c)}>Page {c.page}</button>
      ))}
    </div>
  );
}
