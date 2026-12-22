import { cn } from "@/lib/utils";

type BrandNameProps = {
  className?: string;
  asLogo?: boolean; // Navbar ya Footer mein bara aur styled dikhane ke liye
};

export default function BrandName({ className, asLogo = false }: BrandNameProps) {
  return (
    <span
      className={cn(
        "inline-flex items-baseline select-none",
        asLogo ? "text-2xl tracking-tighter" : "tracking-tight",
        className
      )}
      aria-label="Skillio"
    >
      <span className="font-heading font-bold text-brand">Skill</span>
      <span
        className={cn(
          "font-sans text-current",
          asLogo
            ? "font-light ml-[1px] opacity-95" // Logo mein "io" sleek aur modern dikhega
            : "font-medium" // Normal sentence mein readable rahega
        )}
      >
        io
      </span>
    </span>
  );
}
