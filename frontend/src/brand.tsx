import { Link } from 'react-router-dom'

export function BrandLink({ className }: { className: string }) {
  return <Link to="/" className={'brand-link '+className}>
    <img src="/trikna-icon.png" alt="" width={1254} height={1254}/>
    <span>TRIKNA</span>
  </Link>
}
