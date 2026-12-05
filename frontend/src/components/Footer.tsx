import { wow } from '../lib/wow'

export function Footer() {
  return (
    <footer>
      <div className="container">
        <div className="row">
          <div {...wow('fadeIn', '1s', '0.25s', 'col-lg-12')}>
            <p>
              © Copyright {new Date().getFullYear()} TEK-UP University &mdash; Certified Students. All Rights Reserved.
              <br />Reference: <a rel="nofollow" href="https://tek-up.de/certif/">tek-up.de/certif</a>
            </p>
          </div>
        </div>
      </div>
    </footer>
  )
}
