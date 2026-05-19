export function LoadingSkeleton() {
  return (
    <div className="skeleton-list">
      {[1, 2, 3].map((n) => (
        <div key={n} className="skeleton-card">
          <div className="skeleton-line w-40" />
          <div className="skeleton-line w-80" />
          <div className="skeleton-line w-60" />
        </div>
      ))}
    </div>
  );
}
