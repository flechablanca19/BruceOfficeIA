type BossBoxProps = {
  message: string;
  status: string;
};

const BossBox = ({ message, status }: BossBoxProps) => (
  <div className="boss-message-box">
    <div className="flex justify-between items-baseline mb-2">
      <div className="text-[9px] uppercase tracking-widest font-bold">El jefe dice</div>
      {status ? <div className="text-[8px] uppercase px-2 py-0.5 bg-amber-400/20 text-amber-200 rounded border border-amber-500/40">{status}</div> : null}
    </div>
    <p className="text-[10px] leading-relaxed">{message}</p>
  </div>
);

export { BossBox };
