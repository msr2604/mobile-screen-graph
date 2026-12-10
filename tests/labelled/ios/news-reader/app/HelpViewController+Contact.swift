import SwiftUI
import UIKit

extension HelpViewController {
    @objc func contactTapped() {
        let contact = UIHostingController(rootView: ContactView())
        navigationController?.pushViewController(contact, animated: true)
    }
}
